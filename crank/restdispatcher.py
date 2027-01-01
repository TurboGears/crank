"""REST resource and custom action dispatch."""
from functools import lru_cache
from inspect import Parameter, isfunction, isroutine, signature

from webob.exc import HTTPBadRequest, HTTPMethodNotAllowed, HTTPNotFound

from crank.objectdispatcher import ObjectDispatcher
from crank.util import get_argspec, method_matches_args


# Reserve only the methods REST dispatch implements so other names can be custom actions.
_REST_METHODS = frozenset(('get', 'head', 'options', 'post', 'put', 'patch', 'delete'))


class RestDispatcher(ObjectDispatcher):
    """Routes HTTP methods to collection or member resources and exposes custom actions."""

    _use_index_fallback = False

    def _dispatch(self, state, remainder=None):
        """Enter the controller before resolving mounts, named actions, or resources.

        Named routes take precedence over HTTP method routing, except that OPTIONS
        preflights reach an exposed options() handler before named-route resolution.
        Default and lookup routes are last resorts, not retries after a selected route
        fails. Return the resolved state without calling the selected action.
        """
        self._enter_controller(state, remainder)
        if not hasattr(state, 'http_method'):
            state.http_method = state.request.method.lower()

        if remainder:
            if state.http_method == 'options':
                # CORS preflights target the exact request URL. An exposed options()
                # handler takes precedence over named actions and reserved-name 405s.
                action = self._find_first_exposed(state.controller, ('options',))
                if action is not None:
                    return self._validate_and_set_action(state, action, remainder)
            resolved = self._dispatch_named_route(state, remainder)
            if resolved is not None:
                return resolved
        action = self._select_resource_action(state, remainder)
        if action is not None:
            return self._validate_and_set_action(state, action, remainder)
        return self._dispatch_fallback(state, remainder)

    def _dispatch_named_route(self, state, remainder):
        """Resolve mounts before actions, since a parent ID can look like an action.

        Try a binding direct action before a member action. Supported HTTP method
        names are reserved in action slots even without a handler. A reserved
        first segment can still be a member ID (e.g. ``/post/edit``), so reject it
        only if no member action takes precedence. Once no member action can take
        over, raise on a direct action's argument mismatch.
        Return None only for an unclaimed path.
        """
        controller = state.controller
        # A single segment can only be a direct child mount, checked below.
        if len(remainder) > 1:
            mounted = self._check_for_sub_controllers(state, remainder)
            if mounted is not None:
                return mounted
        name = state.translate_path_piece(remainder[0])
        exposed = self._is_exposed(controller, name)
        if not exposed and self._is_controller(controller, name):
            return self._dispatch_controller(name, getattr(controller, name), state, remainder[1:])
        direct_is_reserved = name.lower() in _REST_METHODS
        if exposed and not direct_is_reserved:
            direct_action = getattr(controller, name)
            if self._matches_action_args(direct_action, state.params, remainder[1:]):
                state.set_action(direct_action, remainder[1:])
                return state
        if len(remainder) > 1:
            name = state.translate_path_piece(remainder[1])
            if name.lower() in _REST_METHODS:
                raise HTTPMethodNotAllowed
            if self._is_exposed(controller, name):
                action = getattr(controller, name)
                if action is not None:
                    return self._validate_and_set_action(state, action, remainder[:1] + remainder[2:])
        if direct_is_reserved:
            raise HTTPMethodNotAllowed
        if exposed:
            _raise_argument_mismatch(state.http_method)
        return None

    def _select_resource_action(self, state, remainder):
        """Select the first exposed handler for the HTTP method and path shape.

        Return None when fallback may handle the request, including paths longer
        than a member URL. A forbidden method or shape stops dispatch with 405.
        """
        if len(remainder) > 1:
            return None

        verb = state.http_method
        if verb not in _REST_METHODS:
            return None

        controller = state.controller
        if verb in ('get', 'head'):
            names = ('get_one', 'get') if remainder else ('get_all', 'get', 'index')
            if verb == 'head':
                names = ('head',) + names
            return self._find_first_exposed(controller, names)
        if not remainder and verb in ('put', 'patch', 'delete'):
            raise HTTPMethodNotAllowed
        if remainder and verb == 'post':
            raise HTTPMethodNotAllowed
        action = self._find_first_exposed(controller, (verb,))
        if action is None and verb == 'patch':
            raise HTTPMethodNotAllowed
        if action is None and verb in ('put', 'delete') and not state._notfound_stack:
            raise HTTPMethodNotAllowed
        return action

    def _validate_and_set_action(self, state, action, remainder):
        """Record the selected action or reject its arguments without falling back."""
        if not self._matches_action_args(action, state.params, remainder):
            _raise_argument_mismatch(state.http_method)
        state.set_action(action, remainder)
        return state

    def _dispatch_fallback(self, state, remainder):
        """Try defaults and lookups from the most recently entered controller back.

        Only a collection POST can continue past a lookup's 404 and raise 405
        on exhaustion; otherwise, propagate the lookup's 404 or raise 404 on
        exhaustion. Once a lookup hands off to a child, that child's result
        or error is final here.
        """
        collection_post = not remainder and state.http_method == 'post'
        while state._notfound_stack:
            kind, callback, args, _ = state._notfound_stack.pop()
            if kind == 'default':
                state.set_action(callback, args)
                return state
            # Skip inapplicable lookups without catching errors from the callback itself.
            try:
                signature(callback).bind(*args)
            except TypeError:
                continue
            try:
                child, child_remainder = callback(*args)
            except HTTPNotFound:
                if not collection_post:
                    raise
                continue
            return self._dispatch_controller(child.__class__.__name__, child, state, child_remainder)
        if collection_post:
            raise HTTPMethodNotAllowed
        raise HTTPNotFound

    def _matches_action_args(self, action, params, remainder):
        """Check whether the action accepts the inputs without changing what it receives."""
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
        """Use the member handler's signature to locate a child mount after parent IDs.

        Record those IDs as routing arguments before delegating to the child.
        Without a mount, return None so the path can still name a custom action.
        """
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


def _raise_argument_mismatch(http_method):
    if http_method in ('post', 'put', 'patch'):
        raise HTTPBadRequest
    raise HTTPNotFound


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
