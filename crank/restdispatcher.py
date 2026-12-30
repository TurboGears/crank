"""
REST dispatch for collection and member resources, named actions and mounts.
"""
from inspect import Parameter, ismethod, signature
from webob.exc import HTTPBadRequest, HTTPMethodNotAllowed, HTTPNotFound
from webob.multidict import MultiDict
from crank.util import get_argspec, method_matches_args
from crank.objectdispatcher import ObjectDispatcher


_MEMBER_MUTATIONS = frozenset({'put', 'patch', 'delete'})
_ARGUMENT_ERRORS = {'post': HTTPBadRequest, 'put': HTTPBadRequest, 'patch': HTTPBadRequest}
# IANA HTTP method names, including translated spellings, and retired aliases.
_RESERVED_ACTIONS = frozenset({
    'acl', 'baseline-control', 'baseline_control', 'bind', 'checkin', 'checkout',
    'connect', 'copy', 'delete', 'get', 'head', 'label', 'link', 'lock', 'merge',
    'mkactivity', 'mkcalendar', 'mkcol', 'mkredirectref', 'mkworkspace', 'move',
    'options', 'orderpatch', 'patch', 'post', 'pri', 'propfind', 'proppatch', 'put',
    'query', 'rebind', 'report', 'search', 'trace', 'unbind', 'uncheckout', 'unlink',
    'unlock', 'update', 'updateredirectref', 'version-control', 'version_control',
    'get_delete', 'post_delete',
})


class RestDispatcher(ObjectDispatcher):
    """Dispatch REST resources by request verb, not by handler name in the path."""

    def _dispatch(self, state, remainder=None):
        if remainder is None:
            remainder = []
        self._enter_controller(state, remainder)
        if not hasattr(state, 'http_method'):
            state.http_method = state.request.method.lower()
            # WebOb's params are read-only; rebuild without losing repeated values.
            if '_method' in state.params:
                state.set_params(MultiDict((k, v) for k, v in state.params.items() if k != '_method'))

        if remainder:
            dispatched = self._dispatch_path(state, remainder)
            if dispatched is not None:
                return dispatched

        verb = state.http_method
        if len(remainder) <= 1:
            if (remainder and verb == 'post') or (not remainder and verb in _MEMBER_MUTATIONS):
                raise HTTPMethodNotAllowed

            candidates = ()
            if verb in ('get', 'head'):
                candidates = ('get_one', 'get') if remainder else ('get_all', 'get', 'index')
                if verb == 'head':
                    candidates = ('head',) + candidates
            elif verb in _MEMBER_MUTATIONS or verb in ('post', 'options'):
                candidates = (verb,)

            action = self._find_first_exposed(state.controller, candidates)
            if action is not None:
                if not self._action_matches_args(state, action, remainder):
                    raise _ARGUMENT_ERRORS.get(verb, HTTPNotFound)
                state.set_action(action, remainder)
                return state
            if verb in _MEMBER_MUTATIONS:
                raise HTTPMethodNotAllowed

        # Keep the shared hook stack, but never let it infer an index route.
        if state._notfound_stack:
            return self._dispatch_first_found_default_or_lookup(state, remainder)
        if verb == 'post' and not remainder:
            raise HTTPMethodNotAllowed
        raise HTTPNotFound

    def _dispatch_path(self, state, remainder):
        dispatched = self._check_for_sub_controllers(state, remainder, variadic=False)
        if dispatched is not None:
            return dispatched

        controller = state.controller
        first = state.translate_path_piece(remainder[0])
        if self._is_controller(controller, first):
            return self._dispatch_controller(first, getattr(controller, first), state, remainder[1:])

        reserved = mismatched = False
        for offset, piece in enumerate(remainder[:2]):
            name = state.translate_path_piece(piece) if offset else first
            if name in _RESERVED_ACTIONS:
                reserved = True
            elif self._is_exposed(controller, name):
                action = getattr(controller, name)
                args = remainder[:offset] + remainder[offset + 1:]
                if self._action_matches_args(state, action, args):
                    state.set_action(action, args)
                    return state
                mismatched = True

        # Scan for variadic mounts only once no named action has claimed its arguments.
        dispatched = self._check_for_sub_controllers(state, remainder, variadic=True)
        if dispatched is not None:
            return dispatched
        if reserved:
            raise HTTPMethodNotAllowed
        if mismatched:
            raise _ARGUMENT_ERRORS.get(state.http_method, HTTPNotFound)

    def _check_for_sub_controllers(self, state, remainder, *, variadic):
        if len(remainder) < 2:
            return
        controller = state.controller
        for name in ('get_one', 'get'):
            parent_get = getattr(controller, name, None)
            if ismethod(parent_get):
                break
        else:
            return

        fixed_args, var_args, _, _ = get_argspec(parent_get)
        if bool(var_args) != variadic:
            return
        offsets = range(1, len(remainder)) if var_args else (len(fixed_args),)
        for offset in offsets:
            if not 0 < offset < len(remainder):
                continue
            mount = state.translate_path_piece(remainder[offset])
            if self._is_controller(controller, mount):
                state.add_routing_args(mount, remainder[:offset], fixed_args, var_args)
                return self._dispatch_controller(mount, getattr(controller, mount), state, remainder[offset + 1:])

    def _find_first_exposed(self, controller, methods):
        for method in methods:
            if self._is_exposed(controller, method):
                return getattr(controller, method)

    def _action_matches_args(self, state, action, remainder):
        params = state.params
        parameters = signature(action).parameters.values()
        # Validate slots the shared matcher omits without changing the action's arguments.
        positional_only = [p for p in parameters if p.kind == Parameter.POSITIONAL_ONLY]
        if len(remainder) < sum(p.default is Parameter.empty for p in positional_only):
            return False
        keyword_only = {p.name: p.default for p in parameters if p.kind == Parameter.KEYWORD_ONLY}
        if any(default is Parameter.empty and name not in params for name, default in keyword_only.items()):
            return False
        if keyword_only:
            params = MultiDict((k, v) for k, v in params.items() if k not in keyword_only)
        return method_matches_args(action, params, remainder[len(positional_only):], self._use_lax_params)

    def _is_controller(self, controller, name):
        """Override to define how an object is determined to be a controller."""
        child = getattr(controller, name, None)
        dispatch = getattr(child, '_dispatch', None)
        # Bare child objects inherit dispatch; scalar attributes are not mounts.
        return callable(dispatch) or (dispatch is None and not callable(child) and hasattr(child, '__dict__'))
