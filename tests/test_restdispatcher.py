from urllib.parse import urlencode

import pytest
from webob import Request
from webob.exc import HTTPBadRequest, HTTPMethodNotAllowed, HTTPNotFound

from crank.dispatchstate import DispatchState
from crank.objectdispatcher import ObjectDispatcher
from crank.restdispatcher import RestDispatcher


class Users(RestDispatcher):
    def get_all(self):
        pass

    def get_one(self, user_id):
        pass

    def post(self, **params):
        pass

    def put(self, user_id):
        pass

    def patch(self, user_id):
        pass

    def delete(self, user_id):
        pass

    def options(self, user_id=None):
        pass

    def new(self, *args):
        pass

    def edit(self, user_id):
        pass

    def approve(self, user_id, *args):
        pass

    def get_edit(self, user_id):
        pass

    def post_edit(self, user_id):
        pass

    def get_delete(self, user_id):
        pass

    def post_delete(self, user_id):
        pass


@pytest.mark.parametrize('verb, path, action, args', (
    ('GET', '/', 'get_all', []),
    ('POST', '/', 'post', []),
    ('OPTIONS', '/', 'options', []),
    ('HEAD', '/', 'get_all', []),
    ('GET', '/unknown-id', 'get_one', ['unknown-id']),
    ('PUT', '/1', 'put', ['1']),
    ('PATCH', '/1', 'patch', ['1']),
    ('DELETE', '/1', 'delete', ['1']),
    ('OPTIONS', '/1', 'options', ['1']),
    ('HEAD', '/1', 'get_one', ['1']),
))
def test_resource_routes(verb, path, action, args):
    users = Users()
    state = DispatchState(Request.blank(path, method=verb), users).resolve()
    assert state.action == getattr(users, action)
    assert state.remainder == args
    assert state.http_method == verb.lower()


@pytest.mark.parametrize('verb, path', (
    ('PUT', '/'), ('PATCH', '/'), ('DELETE', '/'),
    ('POST', '/1'), ('POST', '/1?_method=DELETE'),
))
def test_forbidden_resource_shapes_do_not_try_default(verb, path):
    class WithDefault(Users):
        def _default(self, *args):
            pass

    with pytest.raises(HTTPMethodNotAllowed):
        DispatchState(Request.blank(path, method=verb), WithDefault()).resolve()


@pytest.mark.parametrize('verb, path', (
    ('GET', '/get'), ('PUT', '/post'), ('GET', '/delete'), ('POST', '/delete'),
    ('GET', '/head'), ('GET', '/options'), ('GET', '/connect'), ('GET', '/trace'),
    ('POST', '/delete/1'), ('OPTIONS', '/1/get'), ('GET', '/1/post'),
    ('GET', '/1/put'), ('DELETE', '/1/patch'), ('GET', '/1/delete'),
    ('PATCH', '/1/delete'), ('HEAD', '/1/delete'), ('CUSTOM', '/1/delete'),
    ('GET', '/get_delete'), ('GET', '/1/get_delete'),
    ('POST', '/post_delete'), ('DELETE', '/1/post_delete'),
))
def test_verb_names_and_retired_aliases_are_not_path_actions(verb, path):
    with pytest.raises(HTTPMethodNotAllowed):
        DispatchState(Request.blank(path, method=verb), Users()).resolve()


class WithWebDAVMethods(Users):
    def propfind(self, *args):
        pass

    def version_control(self, *args):
        pass


@pytest.mark.parametrize('verb, path, translator', (
    ('GET', '/propfind', None), ('POST', '/1/propfind', None),
    ('GET', '/version-control', None), ('POST', '/1/version-control', True),
))
def test_registered_method_names_are_reserved(verb, path, translator):
    with pytest.raises(HTTPMethodNotAllowed):
        DispatchState(Request.blank(path, method=verb), WithWebDAVMethods(), path_translator=translator).resolve()


def test_reserved_method_name_does_not_add_a_resource_handler():
    with pytest.raises(HTTPNotFound):
        DispatchState(Request.blank('/1', method='PROPFIND'), WithWebDAVMethods()).resolve()


@pytest.mark.parametrize('verb', ('GET', 'POST', 'PUT', 'PATCH', 'DELETE', 'HEAD', 'OPTIONS', 'CUSTOM'))
@pytest.mark.parametrize('path, action, args', (
    ('/new/delete', 'new', ['delete']),
    ('/one.id/edit', 'edit', ['one.id']),
    ('/one.id/approve/put/more.args', 'approve', ['one.id', 'put', 'more.args']),
    ('/one.id/get-edit', 'get_edit', ['one.id']),
))
def test_named_actions_take_raw_args_without_verb_selection(verb, path, action, args):
    users = Users()
    state = DispatchState(Request.blank(path, method=verb), users,
                          path_translator=True, strip_extension=False).resolve()
    assert state.action == getattr(users, action)
    assert state.remainder == args


class Basic(RestDispatcher):
    def get(self, user_id=None):
        pass

    def index(self, *args):
        pass


class IndexOnly(RestDispatcher):
    def index(self, *args):
        pass


@pytest.mark.parametrize('verb', ('GET', 'HEAD'))
@pytest.mark.parametrize('controller, path, action, args', (
    (Basic, '/', 'get', []),
    (Basic, '/1', 'get', ['1']),
    (IndexOnly, '/', 'index', []),
))
def test_get_resource_candidates(verb, controller, path, action, args):
    controller = controller()
    state = DispatchState(Request.blank(path, method=verb), controller).resolve()
    assert state.action == getattr(controller, action)
    assert state.remainder == args


@pytest.mark.parametrize('verb, path', (
    ('GET', '/unknown'), ('HEAD', '/unknown'), ('GET', '/one/two'),
    ('OPTIONS', '/'), ('OPTIONS', '/1'), ('CUSTOM', '/'),
))
def test_implicit_index_is_not_a_rest_fallback(verb, path):
    with pytest.raises(HTTPNotFound):
        DispatchState(Request.blank(path, method=verb), IndexOnly()).resolve()


@pytest.mark.parametrize('verb, path', (('GET', '/1/edit'), ('CUSTOM', '/')))
def test_no_inferred_prefixed_actions(verb, path):
    class PrefixedOnly(RestDispatcher):
        def get_edit(self, user_id):
            pass

        def post_custom(self):
            pass

    with pytest.raises(HTTPNotFound):
        DispatchState(Request.blank(path, method=verb), PrefixedOnly()).resolve()


def test_get_one_is_not_a_collection_handler():
    class MemberOnly(RestDispatcher):
        def get_one(self, user_id=None):
            pass

    with pytest.raises(HTTPNotFound):
        DispatchState(Request.blank('/'), MemberOnly()).resolve()


@pytest.mark.parametrize('path, action, args', (
    ('/', 'head', []), ('/1', 'head', ['1']), ('/1/edit', 'edit', ['1']),
))
def test_head_override_only_applies_to_resource_routes(path, action, args):
    class WithHead(Users):
        def head(self, user_id=None):
            pass

    controller = WithHead()
    state = DispatchState(Request.blank(path, method='HEAD'), controller).resolve()
    assert state.action == getattr(controller, action)
    assert state.remainder == args
    assert state.http_method == 'head'


def test_head_override_mismatch_does_not_try_get():
    class WithHead(Users):
        def head(self):
            pass

    with pytest.raises(HTTPNotFound):
        DispatchState(Request.blank('/1', method='HEAD'), WithHead()).resolve()


class RequiredArgs(Basic):
    def get_all(self, required):
        pass

    def get_one(self, user_id, required):
        pass

    def head(self, user_id, required):
        pass

    def post(self, required):
        pass

    def put(self, user_id, required):
        pass

    def patch(self, user_id, required):
        pass

    def delete(self, user_id, required):
        pass

    def edit(self, user_id, required):
        pass

    def _default(self, *args):
        pass


@pytest.mark.parametrize('verb, path, error', (
    ('GET', '/', HTTPNotFound), ('GET', '/1', HTTPNotFound),
    ('GET', '/1/edit', HTTPNotFound), ('DELETE', '/1', HTTPNotFound),
    ('HEAD', '/', HTTPNotFound), ('HEAD', '/1', HTTPNotFound),
    ('POST', '/', HTTPBadRequest), ('PUT', '/1', HTTPBadRequest),
    ('PATCH', '/1', HTTPBadRequest), ('POST', '/1/edit', HTTPBadRequest),
    ('POST', '/?required=yes&extra=no', HTTPBadRequest),
))
def test_signature_mismatch_does_not_try_another_action_or_default(verb, path, error):
    with pytest.raises(error):
        DispatchState(Request.blank(path, method=verb), RequiredArgs()).resolve()


@pytest.mark.parametrize('verb, path, args', (
    ('POST', '/?required=yes', []),
    ('PUT', '/1?required=yes', ['1']),
    ('PATCH', '/1?required=yes', ['1']),
))
def test_body_verbs_accept_required_path_and_keyword_arguments(verb, path, args):
    controller = RequiredArgs()
    state = DispatchState(Request.blank(path, method=verb), controller).resolve()
    assert state.action == getattr(controller, verb.lower())
    assert state.remainder == args
    assert state.params['required'] == 'yes'


class MixedSignatureAction(RestDispatcher):
    def display(self, user_id, /, reason):
        return user_id, reason


def test_named_action_receives_positional_only_path_and_named_arguments():
    controller = MixedSignatureAction()
    state = DispatchState(Request.blank('/display/42?reason=verified'), controller).resolve()
    assert state.action == controller.display
    assert state.remainder == ['42']
    assert state.action(*state.remainder, **state.params) == ('42', 'verified')


@pytest.mark.parametrize('path', ('/display/42', '/display?reason=verified'))
def test_mixed_signature_action_rejects_missing_arguments(path):
    with pytest.raises(HTTPNotFound):
        DispatchState(Request.blank(path), MixedSignatureAction()).resolve()


def test_mixed_signature_action_preserves_lax_params():
    controller = MixedSignatureAction()
    controller._use_lax_params = True
    state = DispatchState(Request.blank('/display/42?reason=verified&extra=yes'), controller).resolve()
    assert state.action == controller.display
    assert state.remainder == ['42']
    assert dict(state.params) == {'reason': 'verified', 'extra': 'yes'}


class KeywordOnlyAction(RestDispatcher):
    def approve(self, user_id, *, dry_run, notify='no'):
        return user_id, dry_run, notify


@pytest.mark.parametrize('params, notify', (
    ({'dry_run': 'yes'}, 'no'),
    ({'dry_run': 'yes', 'notify': 'yes'}, 'yes'),
))
def test_rest_action_receives_keyword_only_params(params, notify):
    controller = KeywordOnlyAction()
    request = Request.blank(f'/1/approve?{urlencode(params)}', method='POST')
    state = DispatchState(request, controller).resolve()
    assert state.action == controller.approve
    assert state.remainder == ['1']
    assert dict(state.params) == params
    assert state.action(*state.remainder, **state.params) == ('1', 'yes', notify)


@pytest.mark.parametrize('query, lax', (
    ('notify=yes', False), ('notify=yes', True), ('dry_run=yes&extra=no', False),
))
def test_keyword_only_matching_requires_declared_args_and_respects_strictness(query, lax):
    controller = KeywordOnlyAction()
    controller._use_lax_params = lax
    with pytest.raises(HTTPBadRequest):
        DispatchState(Request.blank(f'/1/approve?{query}', method='POST'), controller).resolve()


def test_keyword_only_matching_keeps_lax_params_for_the_caller():
    controller = KeywordOnlyAction()
    controller._use_lax_params = True
    state = DispatchState(Request.blank('/1/approve?dry_run=yes&extra=no', method='POST'), controller).resolve()
    assert state.action == controller.approve
    assert state.remainder == ['1']
    assert dict(state.params) == {'dry_run': 'yes', 'extra': 'no'}


class Plain(ObjectDispatcher):
    def index(self):
        pass

    def delete(self, *args):
        pass

    def view(self, *args):
        pass


class WithLookup(Basic):
    def _lookup(self, *args):
        return Plain(), args[1:]


class WithDefault(WithLookup):
    def _default(self, *args):
        pass

    def post_delete(self, user_id):
        pass

    def post_custom(self):
        pass


@pytest.mark.parametrize('controller, target, action, path, verb, args', (
    (WithDefault, WithDefault, '_default', '/', 'POST', []),
    (WithLookup, Plain, 'index', '/', 'POST', []),
    (WithDefault, WithDefault, '_default', '/one/two/three', 'POST', ['one', 'two', 'three']),
    (WithDefault, WithDefault, '_default', '/', 'CUSTOM', []),
    (WithLookup, Plain, 'view', '/unknown/view/delete', 'GET', ['delete']),
    (WithLookup, Plain, 'view', '/unknown/view/delete', 'HEAD', ['delete']),
))
def test_unmatched_routes_and_absent_collection_post_use_fallback(controller, target, action, path, verb, args):
    state = DispatchState(Request.blank(path, method=verb), controller()).resolve()
    assert type(state.controller) is target
    assert state.action == getattr(state.controller, action)
    assert tuple(state.remainder) == tuple(args)


@pytest.mark.parametrize('verb, path', (
    ('PUT', '/1'), ('PATCH', '/1'), ('DELETE', '/1'), ('POST', '/'),
))
def test_absent_body_handler_without_fallback_is_not_allowed(verb, path):
    with pytest.raises(HTTPMethodNotAllowed):
        DispatchState(Request.blank(path, method=verb), IndexOnly()).resolve()


@pytest.mark.parametrize('verb', ('PUT', 'PATCH', 'DELETE'))
def test_absent_member_mutation_does_not_try_fallback_or_delete_alias(verb):
    with pytest.raises(HTTPMethodNotAllowed):
        DispatchState(Request.blank('/1', method=verb), WithDefault()).resolve()


def test_collection_post_preserves_lookup_not_found():
    class RejectingLookup(RestDispatcher):
        def _lookup(self, *args):
            raise HTTPNotFound

    with pytest.raises(HTTPNotFound):
        DispatchState(Request.blank('/', method='POST'), RejectingLookup()).resolve()


class Orders(RestDispatcher):
    def get_all(self):
        pass

    def post(self):
        pass

    def get_one(self, order_id):
        pass

    def delete(self, order_id):
        pass


class WithMounts(Users):
    order_items = Orders()
    plain = Plain()


class VarargParent(WithMounts):
    def get_one(self, *ids):
        pass


@pytest.mark.parametrize('verb, path, action, args, routing_args', (
    ('GET', '/raw.id/order-items/', 'get_all', [], {'user_id': 'raw.id'}),
    ('GET', '/options/order-items/', 'get_all', [], {'user_id': 'options'}),
    ('GET', '/1/order-items/5', 'get_one', ['5'], {'user_id': '1'}),
    ('HEAD', '/1/order-items/5', 'get_one', ['5'], {'user_id': '1'}),
    ('DELETE', '/1/order-items/5', 'delete', ['5'], {'user_id': '1'}),
    ('GET', '/order-items/5', 'get_one', ['5'], {}),
    ('POST', '/order-items', 'post', [], {}),
    ('POST', '/1/order-items', 'post', [], {'user_id': '1'}),
))
def test_rest_mounts_dispatch_recursively(verb, path, action, args, routing_args):
    controller = WithMounts()
    state = DispatchState(Request.blank(path, method=verb), controller,
                          path_translator=True).resolve()
    assert state.action == getattr(controller.order_items, action)
    assert state.remainder == args
    assert state.routing_args == routing_args


def test_member_post_with_form_override_still_returns_405():
    request = Request.blank('/1', method='POST', body=b'_method=DELETE',
                            content_type='application/x-www-form-urlencoded')
    with pytest.raises(HTTPMethodNotAllowed):
        DispatchState(request, Users()).resolve()


def test_method_override_dropped_before_child_dispatch():
    state = DispatchState(Request.blank('/1/order-items/5?_method=DELETE'), WithMounts(),
                          path_translator=True).resolve()
    assert state.action.__name__ == 'get_one'
    assert state.http_method == 'get'
    assert '_method' not in state.params


def test_reserved_method_guard_applies_in_nested_rest_controller():
    with pytest.raises(HTTPMethodNotAllowed):
        DispatchState(Request.blank('/options/order-items/5/delete'), WithMounts(),
                      path_translator=True).resolve()


def test_variadic_parent_checks_direct_mount_before_later_mounts():
    controller = VarargParent()
    state = DispatchState(Request.blank('/plain/delete/order_items'), controller).resolve()
    assert state.action == controller.plain.delete
    assert state.remainder == ['order_items']
    assert state.routing_args == {}


def test_bare_member_child_inherits_rest_dispatch():
    class BareOrders:
        def get_all(self):
            pass

    controller = Users()
    controller.orders = BareOrders()
    state = DispatchState(Request.blank('/1/orders'), controller).resolve()
    assert state.action == controller.orders.get_all
    assert state.routing_args == {'user_id': '1'}
    assert state.remainder == []


def test_data_attribute_can_be_a_member_id():
    class WithCaption(Users):
        caption = 'Users'

    controller = WithCaption()
    state = DispatchState(Request.blank('/caption', method='DELETE'), controller).resolve()
    assert state.action == controller.delete
    assert state.remainder == ['caption']


@pytest.mark.parametrize('slug', ('new', 'plain'))
def test_fixed_member_mount_takes_precedence_over_a_direct_route(slug):
    controller = WithMounts()
    state = DispatchState(Request.blank(f'/{slug}/order_items/5'), controller).resolve()
    assert state.action == controller.order_items.get_one
    assert state.routing_args == {'user_id': slug}
    assert state.remainder == ['5']


class NoArgAction(WithMounts):
    def new(self):
        pass

    def _default(self, *args):
        pass


@pytest.mark.parametrize('controller, action, args', (
    (WithMounts, 'new', ['edit']), (VarargParent, 'new', ['edit']),
    (NoArgAction, 'edit', ['new']),
))
def test_first_binding_named_action_wins(controller, action, args):
    controller = controller()
    state = DispatchState(Request.blank('/new/edit'), controller).resolve()
    assert state.action == getattr(controller, action)
    assert state.remainder == args


@pytest.mark.parametrize('verb, path, error', (
    ('GET', '/new/edit/extra', HTTPNotFound),
    ('POST', '/new/edit/extra', HTTPBadRequest),
    ('POST', '/new/delete', HTTPMethodNotAllowed),
))
def test_nonbinding_named_actions_do_not_try_default(verb, path, error):
    with pytest.raises(error):
        DispatchState(Request.blank(path, method=verb), NoArgAction()).resolve()


@pytest.mark.parametrize('parent_ids', (['new'], ['1', 'approve'], ['options']))
def test_variadic_mount_takes_precedence_over_a_named_action(parent_ids):
    controller = VarargParent()
    state = DispatchState(Request.blank(f'/{"/".join(parent_ids)}/order_items/5'), controller).resolve()
    assert state.action == controller.order_items.get_one
    assert state.routing_args == {'order_items': parent_ids}
    assert state.remainder == ['5']


def test_vararg_parent_mount_records_consumed_args():
    controller = VarargParent()
    state = DispatchState(Request.blank('/1/2/3/order-items/5'), controller,
                          path_translator=True).resolve()
    assert state.action == controller.order_items.get_one
    assert state.remainder == ['5']
    assert state.routing_args == {'order_items': ['1', '2', '3']}


def test_parent_mount_retains_get_signature_fallback():
    class GetParent(RestDispatcher):
        order_items = Orders()

        def get(self, account_id, user_id):
            pass

    controller = GetParent()
    state = DispatchState(Request.blank('/42/1/order_items/5'), controller).resolve()
    assert state.action == controller.order_items.get_one
    assert state.routing_args == {'account_id': '42', 'user_id': '1'}
    assert state.remainder == ['5']


@pytest.mark.parametrize('path, routing_args', (('/delete/5', {}), ('/1/delete/5', {'user_id': '1'})))
def test_a_real_verb_named_child_mount_is_traversable(path, routing_args):
    class WithVerbMount(Users):
        delete = Orders()

    controller = WithVerbMount()
    state = DispatchState(Request.blank(path), controller).resolve()
    assert state.action == controller.delete.get_one
    assert state.remainder == ['5']
    assert state.routing_args == routing_args


def test_handler_selection_respects_exposure():
    class Restricted(Users, Basic):
        def _is_exposed(self, controller, name):
            return name not in {'get_all', 'get_one', 'head', 'approve'} and super()._is_exposed(controller, name)

        def head(self, *args):
            pass

    controller = Restricted()
    state = DispatchState(Request.blank('/1', method='HEAD'), controller).resolve()
    assert state.action == controller.get
    with pytest.raises(HTTPNotFound):
        DispatchState(Request.blank('/1/approve'), controller).resolve()


@pytest.mark.parametrize('verb, path, body, key, values, action', (
    ('GET', '/1?_method=POST', None, None, [], 'get_one'),
    ('POST', '/?_method=DELETE&_method=PUT&tag=a&tag=b', None, 'tag', ['a', 'b'], 'post'),
    ('POST', '/?_method=PATCH', b'item=1&item=2&_method=DELETE', 'item', ['1', '2'], 'post'),
))
def test_method_override_is_removed_without_losing_multivalues(verb, path, body, key, values, action):
    options = {'body': body, 'content_type': 'application/x-www-form-urlencoded'} if body else {}
    controller = Users()
    state = DispatchState(Request.blank(path, method=verb, **options), controller).resolve()
    assert state.action == getattr(controller, action)
    assert state.http_method == verb.lower()
    assert '_method' not in state.params
    if key:
        assert state.params.getall(key) == values
    else:
        assert not state.params


class SecurityError(Exception):
    pass


class Secured(Users):
    def _check_security(self):
        raise SecurityError


class NestedSecurity(RestDispatcher):
    secured = Secured()


@pytest.mark.parametrize('target, path', ((Secured, '/via-lookup/1'), (NestedSecurity, '/via-lookup/secured/1')))
def test_lookup_still_checks_rest_controller_security(target, path):
    class Root(ObjectDispatcher):
        def _lookup(self, *args):
            return target(), args[1:]

    with pytest.raises(SecurityError):
        DispatchState(Request.blank(path), Root()).resolve()


def test_rest_controller_is_checked_once_per_entry():
    visits = []

    class SecuredUsers(WithMounts):
        def _check_security(self):
            visits.append(self)

    controller = SecuredUsers()
    state = DispatchState(Request.blank('/1/order_items/5'), controller).resolve()
    assert state.action == controller.order_items.get_one
    assert visits == [controller]
