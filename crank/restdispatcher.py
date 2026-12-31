"""REST resource and custom action dispatch."""
from functools import lru_cache
from inspect import Parameter, isfunction, isroutine, signature

from webob.exc import HTTPBadRequest, HTTPMethodNotAllowed, HTTPNotFound
from webob.multidict import MultiDict

from crank.objectdispatcher import ObjectDispatcher
from crank.util import get_argspec, method_matches_args


_RETIRED_ACTIONS = frozenset({'get_delete', 'post_delete'})
_RESERVED_ACTIONS = _RETIRED_ACTIONS | frozenset('''
    acl baseline_control bind checkin checkout connect copy delete get head label
    link lock m_search merge mkactivity mkcalendar mkcol mkredirectref mkworkspace
    move options orderpatch patch post pri propfind proppatch put query rebind
    report search trace unbind uncheckout unlink unlock update updateredirectref
    version_control
'''.split())


class RestDispatcher(ObjectDispatcher):
    """Routes HTTP methods to collection or member resources and exposes custom actions."""

    _use_index_fallback = False

    def _dispatch(self, state, remainder=None):
        self._enter_controller(state, remainder)
        if not hasattr(state, 'http_method'):
            state.http_method = state.request.method.lower()
            # WebOb's params are read-only and can have repeated values.
            if '_method' in state.params:
                state.set_params(MultiDict((k, v) for k, v in state.params.items() if k != '_method'))

        controller = state.controller
        verb = state.http_method
        mismatch = HTTPBadRequest if verb in ('post', 'put', 'patch') else HTTPNotFound
        action = None
        if remainder:
            # A parent ID can have the same spelling as an exposed action.
            mounted = self._check_for_sub_controllers(state, remainder)
            if mounted is not None:
                return mounted
            name = state.translate_path_piece(remainder[0])
            exposed = self._is_exposed(controller, name)
            if not exposed and self._is_controller(controller, name):
                return self._dispatch_controller(name, getattr(controller, name), state, remainder[1:])
            normalized_name = name.lower().replace('-', '_')
            if normalized_name in _RETIRED_ACTIONS:
                raise HTTPMethodNotAllowed
            reserved_direct = normalized_name in _RESERVED_ACTIONS and (
                exposed or isroutine(getattr(controller, name, None))
            )
            if exposed and not reserved_direct:
                direct_action = getattr(controller, name)
                if self._matches_action_args(direct_action, state.params, remainder[1:]):
                    state.set_action(direct_action, remainder[1:])
                    return state
            if len(remainder) > 1:
                # A nonbinding direct action can instead be the member ID.
                name = state.translate_path_piece(remainder[1])
                if name.lower().replace('-', '_') in _RESERVED_ACTIONS:
                    raise HTTPMethodNotAllowed
                if self._is_exposed(controller, name):
                    action = getattr(controller, name)
                    remainder = remainder[:1] + remainder[2:]
            if action is None:
                if reserved_direct:
                    raise HTTPMethodNotAllowed
                if exposed:
                    raise mismatch

        if action is None and len(remainder) <= 1:
            if verb in ('get', 'head'):
                names = ('get_one', 'get') if remainder else ('get_all', 'get', 'index')
                if verb == 'head':
                    names = ('head',) + names
                action = self._find_first_exposed(controller, names)
            elif verb in ('post', 'put', 'patch', 'delete', 'options'):
                if not remainder and verb in ('put', 'patch', 'delete'):
                    raise HTTPMethodNotAllowed
                if remainder and verb == 'post':
                    raise HTTPMethodNotAllowed
                action = self._find_first_exposed(controller, (verb,))
                if action is None and (
                    verb in ('post', 'patch') or (verb == 'delete' and self._is_exposed(controller, 'post_delete'))
                ):
                    return self._dispatch_fallback(state, allow_default=verb == 'post', missing=HTTPMethodNotAllowed)
                if action is None and verb != 'options' and not state._notfound_stack:
                    raise HTTPMethodNotAllowed

        if action is None:
            return self._dispatch_fallback(state)
        if not self._matches_action_args(action, state.params, remainder):
            raise mismatch
        state.set_action(action, remainder)
        return state

    def _dispatch_fallback(self, state, *, allow_default=True, missing=HTTPNotFound):
        while state._notfound_stack:
            kind, callback, args, _ = state._notfound_stack.pop()
            if kind == 'default':
                if allow_default:
                    state.set_action(callback, args)
                    return state
                continue
            # Skip inapplicable lookups without catching errors from the callback itself.
            try:
                signature(callback).bind(*args)
            except TypeError:
                continue
            try:
                child, remainder = callback(*args)
            except HTTPNotFound as exc:
                if missing is HTTPNotFound:
                    raise
                if not allow_default:
                    raise missing from exc
                continue
            return self._dispatch_controller(child.__class__.__name__, child, state, remainder)
        raise missing

    def _matches_action_args(self, action, params, remainder):
        if not _needs_native_binding(action):
            return method_matches_args(action, params, remainder, self._use_lax_params)
        action_signature = signature(action)
        parameters = action_signature.parameters
        kwargs = dict(params)
        try:
            if self._use_lax_params:
                if not any(p.kind is Parameter.VAR_KEYWORD for p in parameters.values()):
                    kwargs = {name: kwargs[name] for name, p in parameters.items()
                              if p.kind in (Parameter.POSITIONAL_OR_KEYWORD, Parameter.KEYWORD_ONLY) and name in kwargs}
                # Ignore path/query overlap for validation only; the resolver keeps raw params.
                for name in action_signature.bind_partial(*remainder).arguments:
                    if parameters[name].kind is Parameter.POSITIONAL_OR_KEYWORD:
                        kwargs.pop(name, None)
            action_signature.bind(*remainder, **kwargs)
        except TypeError:
            return False
        return True

    def _find_first_exposed(self, controller, methods):
        for method in methods:
            if self._is_exposed(controller, method):
                return getattr(controller, method)

    def _check_for_sub_controllers(self, state, remainder):
        controller = state.controller
        for name in ('get_one', 'get'):
            method = getattr(controller, name, None)
            if callable(method):
                break
        else:
            return

        fixed_args, var_args, _, _ = get_argspec(method)
        offset = len(fixed_args)
        positions = range(len(remainder)) if var_args else range(offset, min(offset + 1, len(remainder)))
        for i in positions:
            name = state.translate_path_piece(remainder[i])
            if not self._is_exposed(controller, name) and self._is_controller(controller, name):
                state.add_routing_args(name, remainder[:i], fixed_args, var_args)
                return self._dispatch_controller(name, getattr(controller, name), state, remainder[i+1:])

    def _is_controller(self, controller, name):
        """Override to define how an object is determined to be a controller."""
        method = getattr(controller, name, None)
        if method is not None:
            return not isroutine(method)


def _needs_native_binding(action):
    if isfunction(action):
        return True  # Exposed static functions have no receiver to strip.
    function = getattr(action, '__func__', action)
    # Cache functions only, so a custom callable or bound receiver is never retained.
    check = _has_bindable_keyword_only_params if isfunction(function) else _has_bindable_keyword_only_params.__wrapped__
    return check(function)


@lru_cache(maxsize=128)
def _has_bindable_keyword_only_params(function):
    params = signature(function).parameters.values()
    # Keep positional-only signatures on legacy matching, including a positional-only receiver.
    return (any(p.kind is Parameter.KEYWORD_ONLY for p in params)
            and not any(p.kind is Parameter.POSITIONAL_ONLY for p in params))
