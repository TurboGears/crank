# encoding: utf-8
import pytest
from crank.restdispatcher import RestDispatcher
from crank.objectdispatcher import ObjectDispatcher
from crank.dispatchstate import DispatchState
from webob import Request
from webob.exc import HTTPBadRequest, HTTPNotFound, HTTPMethodNotAllowed



class MockRequest(object):

    def __init__(self, path, method='GET', params=None):
        self.path_info = path
        self.params = params
        if params is None:
            self.params = {}
        self.method = method

class MockDispatcher(RestDispatcher):

    def post(self):
        pass

    def put(self):
        pass

    def post_delete(self, *args):
        pass

    def get_delete(self, *args):
        pass

    def get_one(self, mock_id):
        pass

    def get_all(self, **kw):
        pass

    def other(self):
        pass

class MockEmbeddedRestDispatcherWithArgs(RestDispatcher):

    def get_one(self, mock_id):
        pass
    def post(self, mock_id):
        pass
    def put(self, mock_id):
        pass
    def delete(self, mock_id):
        pass

class MockDispatcherWithArgs(RestDispatcher):

    def post(self, arg1, **kw):
        pass
    def other(self, *args):
        pass
    sub = MockEmbeddedRestDispatcherWithArgs()


class MockDispatcherWithVarArgs(RestDispatcher):
    def get_one(self, *crazy_args):
        pass
    sub = MockDispatcher()


class MockEmbeddedRestDispatcher(RestDispatcher):
    def get_one(self, mock_id):
        pass
    sub = MockDispatcher()


class MockSimpleDispatcher(RestDispatcher):

    def get(self):
        pass

    def post(self):
        pass

    def delete(self):
        pass

class MockMinimalRestDispatcher(RestDispatcher):
    def get_one(self):
        pass

class MockError(Exception):pass
class MockRestDispatcherWithSecurity(RestDispatcher):
    def _check_security(self):
        raise MockError

    def get_one(self, *args):
        pass

class MockRestDispatcherWithNestedSecurity(RestDispatcher):
    withsec = MockRestDispatcherWithSecurity()

    def get_all(self, *args):
        pass

class MockDispatcherWithLookupOnSecurity(ObjectDispatcher):
    def _lookup(self, *args):
        if 'direct' in args:
            return MockRestDispatcherWithSecurity(), args[1:]
        if 'nested' in args:
            return MockRestDispatcherWithNestedSecurity(), args[1:]

class TestDispatcher:

    def setup_method(self, method):
        self.dispatcher = MockDispatcher()

    def test_create(self):
        pass

    def test_get_all(self):
        req = MockRequest('/')
        state = DispatchState(req, self.dispatcher)
        state = state.resolve()
        assert state.action.__name__ == 'get_all'

    def test_get_one(self):
        req = MockRequest('/asdf')
        state = DispatchState(req, self.dispatcher)
        state = state.resolve()
        assert state.action.__name__ == 'get_one'
        assert state.params == {}, state.params
        assert state.remainder == ['asdf'], state.remainder

    def test_delete_method_override_ignored_on_get(self):
        req = MockRequest('/', params={'_method':'delete'}, method='get')
        state = DispatchState(req, self.dispatcher)
        state = state.resolve()
        assert state.action.__name__ == 'get_all'
        assert state.http_method == 'get'

    def test_put_method_override_ignored_on_get(self):
        req = MockRequest('/', params={'_method':'put'}, method='get')
        state = DispatchState(req, self.dispatcher)
        state = state.resolve()
        assert state.action.__name__ == 'get_all'
        assert state.http_method == 'get'

    def test_put_method_override_ignored_on_post(self):
        req = MockRequest('/', params={'_method':'put'}, method='post')
        state = DispatchState(req, self.dispatcher)
        state = state.resolve()
        assert state.action.__name__ == 'post'
        assert state.http_method == 'post'

    def test_method_override_does_not_break_arg_matching(self):
        # the leftover ?_method param must not make method_matches_args reject
        # an otherwise valid request
        req = MockRequest('/asdf', params={'_method':'get'}, method='get')
        state = DispatchState(req, self.dispatcher)
        state = state.resolve()
        assert state.action.__name__ == 'get_one'
        assert state.params == {}, state.params

    def test_method_override_ignored_on_real_webob_request(self):
        # on a real WebOb request state.params is a read-only NestedMultiDict,
        # so ?_method must be dropped without mutating it in place
        req = Request.blank('/?_method=post', method='GET')
        state = DispatchState(req, self.dispatcher)
        state = state.resolve()
        assert state.action.__name__ == 'get_all'
        assert state.http_method == 'get'
        assert '_method' not in state.params

    def test_method_override_duplicates_dropped_on_real_webob_request(self):
        # a pop would remove only the first value, leaving a live _method
        req = Request.blank('/?_method=delete&_method=put', method='POST')
        state = DispatchState(req, self.dispatcher)
        state = state.resolve()
        assert state.action.__name__ == 'post'
        assert state.http_method == 'post'
        assert state.params == {}, state.params

    def test_method_override_preserves_repeated_query_params(self):
        # dropping ?_method must not collapse repeated params into a plain
        # dict: getall() has to keep returning every value
        req = Request.blank('/?tag=a&tag=b&_method=post', method='GET')
        state = DispatchState(req, self.dispatcher)
        state = state.resolve()
        assert state.action.__name__ == 'get_all'
        assert state.http_method == 'get'
        assert '_method' not in state.params
        assert state.params.getall('tag') == ['a', 'b']



    def test_other_method(self):
        req = MockRequest('/other')
        state = DispatchState(req, self.dispatcher)
        state = state.resolve()
        assert state.action.__name__ == 'other', state.method

class TestSimpleDispatcher:

    def setup_method(self, method):
        self.dispatcher = MockSimpleDispatcher()

    def test_get(self):
        req = MockRequest('/')
        state = DispatchState(req, self.dispatcher)
        state = state.resolve()
        assert state.action.__name__ == 'get'

    def test_delete_method_override_ignored(self):
        req = MockRequest('/', params={'_method':'delete'}, method='post')
        state = DispatchState(req, self.dispatcher)
        state = state.resolve()
        assert state.action.__name__ == 'post'
        assert state.http_method == 'post'

class TestEmbeddedRestDispatcher:

    def setup_method(self, method):
        self.dispatcher = MockEmbeddedRestDispatcher()

    def test_create(self):
        pass

    def test_delete_method_override_ignored(self):
        req = MockRequest('/asdf/sub', params={'_method':'delete'}, method='post')
        state = DispatchState(req, self.dispatcher)
        state = state.resolve()
        assert state.action.__name__ == 'post', state.method
        assert state.controller.__class__.__name__ == 'MockDispatcher', state.controller
        assert state.params == {}, state.params

class TestMinimalRestDispatcher:

    def setup_method(self, method):
        self.dispatcher = MockMinimalRestDispatcher()

    def test_create(self):
        pass

    def test_collection_does_not_fall_back_to_get_one(self):
        with pytest.raises(HTTPNotFound):
            DispatchState(MockRequest('/'), self.dispatcher).resolve()

class TestDispatcherWithArgs:

    def setup_method(self, method):
        self.dispatcher = MockDispatcherWithArgs()

    def test_create(self):
        pass

    def test_post(self):
        req = MockRequest('/', method='post', params={'arg1': 'asdf'})
        state = DispatchState(req, self.dispatcher)
        state = state.resolve()
        assert state.action.__name__ == 'post'

    def test_method_override_does_not_leak_into_kwargs(self):
        req = MockRequest('/', params={'arg1':'asdf', '_method':'delete', 'x':'1'}, method='post')
        state = DispatchState(req, self.dispatcher)
        state = state.resolve()
        assert state.action.__name__ == 'post'
        assert state.params == {'arg1': 'asdf', 'x': '1'}, state.params

    def test_method_override_preserves_repeated_post_params(self):
        # same multi-value guarantee for repeated fields in a POST form body
        req = Request.blank('/?item=1&_method=put', method='POST',
                            body=b'arg1=asdf&item=2&_method=delete',
                            content_type='application/x-www-form-urlencoded')
        state = DispatchState(req, self.dispatcher)
        state = state.resolve()
        assert state.action.__name__ == 'post'
        assert state.http_method == 'post'
        assert '_method' not in state.params
        assert state.params.getall('item') == ['1', '2']

    def test_put(self):
        req = MockRequest('/sub/asdf', method='put')
        state = DispatchState(req, self.dispatcher)
        state = state.resolve()
        assert state.action.__name__ == 'put', state.method

    def test_delete(self):
        req = MockRequest('/sub/asdf', method='delete')
        state = DispatchState(req, self.dispatcher)
        state = state.resolve()
        assert state.action.__name__ == 'delete', state.method

    def test_other(self):
        req = MockRequest('/other', method='post')
        state = DispatchState(req, self.dispatcher)
        state = state.resolve()
        assert state.action.__name__ == 'other'

    def test_other_with_get_method(self):
        req = MockRequest('/other/something', params={'_method':'get'}, method='get')
        state = DispatchState(req, self.dispatcher)
        state = state.resolve()
        assert state.action.__name__ == 'other', state.method

    def test_unmatched_multi_segment_post_is_not_found(self):
        with pytest.raises(HTTPNotFound):
            DispatchState(MockRequest('/aaa/aaa', method='post'), self.dispatcher).resolve()

    def test_delete_allows_custom_action_with_args(self):
        state = DispatchState(MockRequest('/other/asdf', method='delete'),
                              self.dispatcher).resolve()
        assert state.action == self.dispatcher.other
        assert state.remainder == ['asdf']

    def test_missing_delete_handler_is_not_allowed(self):
        with pytest.raises(HTTPMethodNotAllowed):
            DispatchState(MockRequest('/not_found', method='delete'), self.dispatcher).resolve()

    def test_sub_get_one(self):
        req = MockRequest('/sub/mid', method='get')
        state = DispatchState(req, self.dispatcher)
        state = state.resolve()
        assert state.action.__name__ == 'get_one'


class TestDispatcherWithVarArgs:

    def setup_method(self, method):
        self.dispatcher = MockDispatcherWithVarArgs()

    def test_create(self):
        pass

    def test_variadic_parent_mount(self):
        req = MockRequest('/asdf1/asdf2/asdf3/asdf4/sub')
        state = DispatchState(req, self.dispatcher)
        state = state.resolve()
        assert state.action == self.dispatcher.sub.get_all
        assert state.routing_args == {'sub': ['asdf1', 'asdf2', 'asdf3', 'asdf4']}

class MockCustomMethodDispatcher(RestDispatcher):

    def get_custom(self):
        pass

    def post_custom(self):
        pass

class TestCustomMethodDispatcher:

    def setup_method(self, method):
        self.dispatcher = MockCustomMethodDispatcher()

    def test_create(self):
        pass

    def test_implicit_post_custom_handler_is_not_selected(self):
        with pytest.raises(HTTPNotFound):
            DispatchState(MockRequest('/', method='custom'), self.dispatcher).resolve()
        with pytest.raises(HTTPMethodNotAllowed):
            DispatchState(MockRequest('/custom', method='POST'), self.dispatcher).resolve()
        state = DispatchState(MockRequest('/post_custom', method='POST'), self.dispatcher).resolve()
        assert state.action == self.dispatcher.post_custom

    def test_custom_method_override_ignored_on_post(self):
        req = MockRequest('/', params={'_method':'custom'}, method='post')
        with pytest.raises(HTTPMethodNotAllowed):
            DispatchState(req, self.dispatcher).resolve()

    def test_custom_method_override_ignored_on_get(self):
        req = MockRequest('/', params={'_method':'custom'}, method='get')
        state = DispatchState(req, self.dispatcher)
        with pytest.raises(HTTPNotFound):
            state.resolve()

    def test_get_custom_requires_its_explicit_path(self):
        with pytest.raises(HTTPNotFound):
            DispatchState(MockRequest('/custom'), self.dispatcher).resolve()
        state = DispatchState(MockRequest('/get_custom'), self.dispatcher).resolve()
        assert state.action == self.dispatcher.get_custom

    def test_get_fail(self):
        req = MockRequest('/not_found', params={'_method':'custom'}, method='get')
        state = DispatchState(req, self.dispatcher)
        with pytest.raises(HTTPNotFound):
            state = state.resolve()

class SubCustomMethodDispatcher(MockDispatcher):

    sub = MockCustomMethodDispatcher()

class TestSubCustomMethodDispatcher:

    def setup_method(self, method):
        self.dispatcher = SubCustomMethodDispatcher()

    def test_create(self):
        pass

    def test_custom_method_override_ignored_on_get(self):
        req = MockRequest('/sub', params={'_method':'custom'}, method='get')
        state = DispatchState(req, self.dispatcher)
        with pytest.raises(HTTPNotFound):
            state.resolve()

class SubNoGet(RestDispatcher):
    pass

class OtherSubCustomMethodDispatcher(MockDispatcher):
    sub = SubNoGet()

class TestSubNoGetDispatcher:

    def setup_method(self, method):
        self.dispatcher = OtherSubCustomMethodDispatcher()

    def test_create(self):
        pass

    def test_get_not_found(self):
        req = MockRequest('/sub', method='get')
        state = DispatchState(req, self.dispatcher)
        with pytest.raises(HTTPNotFound):
            state = state.resolve()

class TestEmptyDispatcher:
    def setup_method(self, method):
        self.dispatcher = SubNoGet()

    def test_create(self):
        pass

    def test_get_not_found(self):
        req = MockRequest('/sub', method='get')
        state = DispatchState(req, self.dispatcher)
        with pytest.raises(HTTPNotFound):
            state = state.resolve()

class TestRestWithSecurity:
    def setup_method(self, method):
        self.dispatcher = MockDispatcherWithLookupOnSecurity()

    def test_check_security_with_lookup(self):
        req = MockRequest('/direct/a')
        state = DispatchState(req, self.dispatcher)
        with pytest.raises(MockError):
            state = state.resolve()

    def test_check_security_with_nested_lookup(self):
        req = MockRequest('/nested/withsec/a')
        state = DispatchState(req, self.dispatcher)
        with pytest.raises(MockError):
            state = state.resolve()

class TestRestWithLookup:
    class RootController(ObjectDispatcher):
        class rest(RestDispatcher):
            class sub(ObjectDispatcher):
                def method(self):
                    pass
            sub = sub()

            def get(self, itemid):
                return str(itemid)

            def _lookup(self, *args, **kw):
                return self.sub, args[1:]
        rest = rest()

    def setup_method(self, method):
        self.dispatcher = self.RootController()

    def test_rest_with_lookup(self):
        req = MockRequest('/rest/somethingelse/method')
        state = DispatchState(req, self.dispatcher)
        state = state.resolve()
        assert state.controller.__class__.__name__ == 'sub', state.controller
        assert state.action.__name__ == 'method', state.method

    def test_rest_lookup_doesnt_mess_with_get(self):
        req = MockRequest('/rest/25')
        state = DispatchState(req, self.dispatcher)
        state = state.resolve()
        assert state.controller.__class__.__name__ == 'rest', state.controller
        assert state.action.__name__ == 'get', state.method

    def test_rest_lookup_doesnt_mess_with_subcontroller(self):
        req = MockRequest('/rest/sub/method')
        state = DispatchState(req, self.dispatcher)
        state = state.resolve()
        assert state.controller.__class__.__name__ == 'sub', state.controller
        assert state.action.__name__ == 'method', state.method

class TestRestCheckSecurity:
    class RootController(ObjectDispatcher):
        class rest(RestDispatcher):
            def _check_security(self):
                self.trace_security_visits.append(True)
                return True

            def get(self, itemid):
                return str(itemid)

        rest = rest()

    def setup_method(self, method):
        self.security_tracing = []
        self.dispatcher = self.RootController()
        self.dispatcher.rest.trace_security_visits = self.security_tracing

    def test_rest_security_check_only_once(self):
        req = MockRequest('/rest/25')
        state = DispatchState(req, self.dispatcher)
        state = state.resolve()
        assert state.controller.__class__.__name__ == 'rest', state.controller
        assert state.action.__name__ == 'get', state.method
        assert len(self.security_tracing) == 1, self.security_tracing


class BodyMethodDispatcher(RestDispatcher):
    def post(self, required, optional=None):
        pass

    def put(self, required, optional=None):
        pass

    def patch(self, required, optional=None):
        pass

    def get_one(self, required):
        pass

    def delete(self, required):
        pass

    def custom(self, required):
        pass


class BodyMethodDefaultFallbackDispatcher(BodyMethodDispatcher):
    def _default(self, *args, **kwargs):
        pass


class BodyMethodLookupTarget(ObjectDispatcher):
    def index(self):
        pass


class BodyMethodLookupFallbackDispatcher(BodyMethodDispatcher):
    target = BodyMethodLookupTarget()

    def _lookup(self, *args, **kwargs):
        return self.target, args


class AbsentBodyMethodDefaultFallbackDispatcher(RestDispatcher):
    def _default(self, *args, **kwargs):
        pass


class AbsentBodyMethodLookupFallbackDispatcher(RestDispatcher):
    target = BodyMethodLookupTarget()

    def _lookup(self, *args, **kwargs):
        return self.target, args


@pytest.mark.parametrize('method, path', (
    ('POST', '/'), ('PUT', '/1'), ('PATCH', '/1'),
    ('POST', '/custom'), ('PUT', '/custom'), ('PATCH', '/custom'),
    ('POST', '/custom/custom/extra'),
))
@pytest.mark.parametrize('dispatcher', (
    BodyMethodDefaultFallbackDispatcher, BodyMethodLookupFallbackDispatcher,
))
def test_body_method_argument_mismatch_does_not_fall_back(method, path, dispatcher):
    req = MockRequest(path, method=method, params={'unexpected': 'value'})
    with pytest.raises(HTTPBadRequest):
        DispatchState(req, dispatcher()).resolve()


def test_collection_post_missing_required_argument_does_not_fall_back():
    with pytest.raises(HTTPBadRequest):
        DispatchState(MockRequest('/', method='POST'), BodyMethodDefaultFallbackDispatcher()).resolve()


@pytest.mark.parametrize('method, path', (
    ('GET', '/1'), ('DELETE', '/1'), ('HEAD', '/1'),
    ('GET', '/custom'), ('DELETE', '/custom'), ('HEAD', '/custom'),
))
def test_other_method_argument_mismatch_does_not_fall_back(method, path):
    req = MockRequest(path, method=method, params={'unexpected': 'value'})
    with pytest.raises(HTTPNotFound):
        DispatchState(req, BodyMethodDefaultFallbackDispatcher()).resolve()


@pytest.mark.parametrize('dispatcher, action', (
    (AbsentBodyMethodDefaultFallbackDispatcher, '_default'),
    (AbsentBodyMethodLookupFallbackDispatcher, 'index'),
))
def test_absent_collection_post_uses_fallback(dispatcher, action):
    state = DispatchState(MockRequest('/', method='POST'), dispatcher()).resolve()
    assert state.action.__name__ == action


@pytest.mark.parametrize('method, error', (
    ('GET', HTTPNotFound), ('HEAD', HTTPNotFound), ('POST', HTTPMethodNotAllowed),
))
def test_absent_collection_handler_skips_lookup_requiring_path(method, error):
    class WithLookup(RestDispatcher):
        def _lookup(self, name):
            pytest.fail('A collection request has no path argument for this lookup')

    with pytest.raises(error):
        DispatchState(MockRequest('/', method=method), WithLookup()).resolve()


@pytest.mark.parametrize('path, error', (
    ('/1', HTTPMethodNotAllowed), ('/1?_method=DELETE', HTTPMethodNotAllowed),
    ('/catalog/orders', None),
))
def test_post_lookup_only_for_unmatched_path(path, error):
    class WithCatalog(RestDispatcher):
        target = MockDispatcher()

        def get_one(self, item):
            pass

        def _lookup(self, *args):
            return self.target, []

    controller = WithCatalog()
    dispatch = DispatchState(Request.blank(path, method='POST'), controller)
    if error is not None:
        with pytest.raises(error):
            dispatch.resolve()
    else:
        state = dispatch.resolve()
        assert state.action == controller.target.post
        assert state.remainder == []


@pytest.mark.parametrize('method, error, expected', (
    ('POST', HTTPNotFound, HTTPMethodNotAllowed), ('POST', TypeError, TypeError),
    ('GET', HTTPNotFound, HTTPNotFound),
))
def test_absent_collection_handler_lookup_errors(method, error, expected):
    failure = error()

    class WithLookup(RestDispatcher):
        def _lookup(self):
            raise failure

    with pytest.raises(expected) as exc:
        DispatchState(MockRequest('/', method=method), WithLookup()).resolve()
    if error is expected:
        assert exc.value is failure


def test_absent_collection_post_preserves_default_precedence():
    class WithBoth(AbsentBodyMethodDefaultFallbackDispatcher):
        def _lookup(self):
            pytest.fail('The default takes precedence over this lookup')

    controller = WithBoth()
    state = DispatchState(MockRequest('/', method='POST'), controller).resolve()
    assert state.action == controller._default


@pytest.mark.parametrize('method, requires_path', (
    ('GET', True), ('HEAD', True), ('POST', True), ('POST', False),
))
def test_absent_child_collection_handler_uses_parent_default(method, requires_path):
    class LookupRequiresPath(RestDispatcher):
        def _lookup(self, name):
            pytest.fail('A collection request has no path argument for this lookup')

    class LookupDeclines(RestDispatcher):
        def _lookup(self):
            raise HTTPNotFound

    parent = AbsentBodyMethodDefaultFallbackDispatcher()
    parent.child = LookupRequiresPath() if requires_path else LookupDeclines()
    state = DispatchState(MockRequest('/child', method=method), parent).resolve()
    assert state.controller is parent.child
    assert state.action == parent._default
    assert state.remainder == ['child']


def test_absent_collection_post_preserves_lookup_child_error():
    class WithLookup(RestDispatcher):
        target = RestDispatcher()

        def _lookup(self):
            return self.target, ['missing', 'route']

    with pytest.raises(HTTPNotFound):
        DispatchState(MockRequest('/', method='POST'), WithLookup()).resolve()


@pytest.mark.parametrize('method, path', (
    ('PUT', '/'), ('PATCH', '/1'), ('DELETE', '/'), ('POST', '/1'),
))
def test_default_cannot_supply_a_forbidden_resource_route(method, path):
    controller = AbsentBodyMethodDefaultFallbackDispatcher()
    with pytest.raises(HTTPMethodNotAllowed):
        DispatchState(MockRequest(path, method=method), controller).resolve()


@pytest.mark.parametrize('has_post_delete', (False, True))
def test_absent_member_delete_uses_default(has_post_delete):
    class WithLegacyDelete(AbsentBodyMethodDefaultFallbackDispatcher):
        def post_delete(self, item):
            pass

    controller = WithLegacyDelete() if has_post_delete else AbsentBodyMethodDefaultFallbackDispatcher()
    state = DispatchState(MockRequest('/quarterly-report', method='DELETE'), controller).resolve()
    assert state.action == controller._default
    assert state.remainder == ['quarterly-report']


@pytest.mark.parametrize('method, has_post_delete', (
    ('PUT', False), ('DELETE', False), ('DELETE', True), ('OPTIONS', False),
))
def test_absent_member_handler_uses_lookup(method, has_post_delete):
    class WithCatalog(RestDispatcher):
        target = BodyMethodLookupTarget()

        def _lookup(self, name):
            assert name == 'catalog'
            return self.target, []

    class WithLegacyDelete(WithCatalog):
        def post_delete(self, item):
            pass

    controller = WithLegacyDelete() if has_post_delete else WithCatalog()
    state = DispatchState(MockRequest('/catalog', method=method), controller).resolve()
    assert state.action == controller.target.index
    assert state.remainder == []


@pytest.mark.parametrize('method', ('PATCH', 'DELETE'))
@pytest.mark.parametrize('path, target, error', (
    ('/catalog/1', 'catalog', None), ('/dynamic/catalog', 'target', None),
    ('/missing/route', None, HTTPNotFound),
))
def test_patch_and_delete_dispatch_to_mounted_or_lookup_resources(method, path, target, error):
    class WithCatalog(RestDispatcher):
        catalog = BodyMethodDispatcher()
        target = BodyMethodDispatcher()

        def _lookup(self, *args):
            return self.target, ['missing', 'route'] if args[0] == 'missing' else ['1']

    controller = WithCatalog()
    dispatch = DispatchState(MockRequest(path, method=method), controller)
    if error is not None:
        with pytest.raises(error):
            dispatch.resolve()
    else:
        state = dispatch.resolve()
        assert state.controller is getattr(controller, target)
        assert state.action == getattr(state.controller, method.lower())
        assert state.remainder == ['1']


def test_absent_options_without_fallback_is_not_found():
    with pytest.raises(HTTPNotFound):
        DispatchState(MockRequest('/', method='OPTIONS'), RestDispatcher()).resolve()


@pytest.mark.parametrize('path', ('/one/two', '/one/search', '/one/post_delete'))
def test_unmatched_path_uses_default_instead_of_index(path):
    class WithIndex(AbsentBodyMethodDefaultFallbackDispatcher):
        def index(self, *args):
            pass

    controller = WithIndex()
    state = DispatchState(MockRequest(path), controller).resolve()
    assert state.action == controller._default
    assert state.remainder == path[1:].split('/')


class OrdersDispatcher(RestDispatcher):
    def get_all(self):
        pass

    def get_one(self, order_id):
        pass

    def delete(self, order_id):
        pass


class UserDispatcher(BodyMethodDispatcher):
    orders = OrdersDispatcher()

    def get_all(self):
        pass

    def post(self, *args, **kw):
        pass

    def get(self, *args):
        pass

    def index(self, *args):
        pass

    def options(self):
        pass

    def trace(self):
        pass

    def propfind(self):
        pass

    def version_control(self):
        pass

    def new(self):
        pass

    def edit(self, user_id):
        pass

    def approve(self, user_id):
        pass

    def named_action(self, arg):
        pass

    def compare(self, user_id, other_id):
        pass


@pytest.mark.parametrize('method, path, action, args, routing_args', (
    ('GET', '/', 'get_all', [], {}),
    ('POST', '/', 'post', [], {}),
    ('OPTIONS', '/', 'options', [], {}),
    ('HEAD', '/', 'get_all', [], {}),
    ('GET', '/1', 'get_one', ['1'], {}),
    ('PUT', '/1', 'put', ['1'], {}),
    ('PATCH', '/1', 'patch', ['1'], {}),
    ('DELETE', '/1', 'delete', ['1'], {}),
    ('HEAD', '/1', 'get_one', ['1'], {}),
    ('GET', '/new', 'new', [], {}),
    ('GET', '/1/edit', 'edit', ['1'], {}),
    ('GET', '/new/edit', 'edit', ['new'], {}),
    ('GET', '/post/edit', 'edit', ['post'], {}),
    ('GET', '/post_delete/edit', 'edit', ['post_delete'], {}),
    ('GET', '/version-control', 'version_control', [], {}),
    ('GET', '/named_action/edit', 'named_action', ['edit'], {}),
    ('GET', '/1/approve', 'approve', ['1'], {}),
    ('GET', '/1/compare/extra', 'compare', ['1', 'extra'], {}),
    ('POST', '/1/edit', 'edit', ['1'], {}),
    ('HEAD', '/1/edit', 'edit', ['1'], {}),
    ('DELETE', '/1/approve', 'approve', ['1'], {}),
    ('POST', '/named-action/post', 'named_action', ['post'], {}),
    ('GET', '/1/orders/', 'get_all', [], {'required': '1'}),
    ('GET', '/1/orders/5', 'get_one', ['5'], {'required': '1'}),
    ('DELETE', '/1/orders/5', 'delete', ['5'], {'required': '1'}),
    ('HEAD', '/1/orders/5', 'get_one', ['5'], {'required': '1'}),
))
def test_user_routes(method, path, action, args, routing_args):
    class Admin(ObjectDispatcher):
        user = UserDispatcher()

    class Root(ObjectDispatcher):
        admin = Admin()

    root = Root()
    request = Request.blank(f'/admin/user{path}', method=method)
    state = DispatchState(request, root, path_translator=True).resolve()
    user = root.admin.user
    controller = user.orders if routing_args else user
    assert state.controller is controller
    assert state.action == getattr(controller, action)
    assert state.remainder == args
    assert state.routing_args == routing_args
    assert state.http_method == method.lower()


@pytest.mark.parametrize('prefix, args', (('', []), ('/1', ['1'])))
def test_custom_actions_respect_controller_exposure(prefix, args):
    class SelectiveExposure(RestDispatcher):
        def visible(self, *args):
            pass

        def hidden(self, *args):
            pass

        def _is_exposed(self, controller, name):
            return name == 'visible' and super()._is_exposed(controller, name)

    controller = SelectiveExposure()
    state = DispatchState(MockRequest(f'{prefix}/visible'), controller).resolve()
    assert state.action == controller.visible
    assert state.remainder == args
    with pytest.raises(HTTPNotFound):
        DispatchState(MockRequest(f'{prefix}/hidden'), controller).resolve()


@pytest.mark.parametrize('verb_name', ('GET', 'HEAD'))
def test_verb_word_without_a_method_is_a_member_id(verb_name):
    controller = UserDispatcher()
    state = DispatchState(MockRequest('/search', method=verb_name), controller).resolve()
    assert state.action == controller.get_one
    assert state.remainder == ['search']


def test_member_mount_takes_precedence_over_direct_action():
    controller = UserDispatcher()
    state = DispatchState(MockRequest('/edit/orders'), controller).resolve()
    assert state.action == controller.orders.get_all
    assert state.routing_args == {'required': 'edit'}


def test_variadic_parent_mount_can_omit_optional_argument():
    class Parent(RestDispatcher):
        orders = OrdersDispatcher()

        def get_one(self, user_id, locale='en', *args):
            pass

    controller = Parent()
    state = DispatchState(MockRequest('/1/orders'), controller).resolve()
    assert state.action == controller.orders.get_all
    assert state.routing_args == {'user_id': '1'}


@pytest.mark.parametrize('method', ('GET', 'HEAD'))
def test_collection_keyword_only_input(method):
    class WithPages(RestDispatcher):
        def get_all(self, *, page):
            pass

    controller = WithPages()
    state = DispatchState(Request.blank('/?page=2', method=method), controller).resolve()
    assert state.action == controller.get_all
    assert state.remainder == []
    assert state.params['page'] == '2'
    with pytest.raises(HTTPNotFound):
        DispatchState(Request.blank('/', method=method), controller).resolve()


@pytest.mark.parametrize('method, args, action, error', (
    ('GET', ['1'], 'get_one', HTTPNotFound), ('HEAD', ['1'], 'get_one', HTTPNotFound),
    ('POST', [], 'post', HTTPBadRequest), ('PUT', ['1'], 'put', HTTPBadRequest),
    ('PATCH', ['1'], 'patch', HTTPBadRequest),
))
def test_resource_keyword_only_input(method, args, action, error):
    class WithLocale(RestDispatcher):
        def get_one(self, item, *, locale):
            pass

        put = patch = get_one

        def post(self, *, locale):
            pass

    controller = WithLocale()
    path = '/' + '/'.join(args)
    with pytest.raises(error):
        DispatchState(Request.blank(path, method=method), controller).resolve()
    state = DispatchState(Request.blank(f'{path}?locale=en', method=method), controller).resolve()
    assert state.action == getattr(controller, action)
    assert state.remainder == args
    assert state.params['locale'] == 'en'


@pytest.mark.parametrize('method, error', (('GET', HTTPNotFound), ('POST', HTTPBadRequest)))
def test_custom_action_keyword_only_input(method, error):
    class WithHint(RestDispatcher):
        def hint(self, *, text):
            pass

    controller = WithHint()
    state = DispatchState(Request.blank('/hint?text=hello', method=method), controller).resolve()
    assert state.action == controller.hint
    assert state.params['text'] == 'hello'
    with pytest.raises(error):
        DispatchState(Request.blank('/hint', method=method), controller).resolve()


@pytest.mark.parametrize('lax', (False, True), ids=('strict', 'lax'))
@pytest.mark.parametrize('method, path, error', (
    ('GET', '/1/edit', HTTPNotFound), ('POST', '/edit/1', HTTPBadRequest),
))
def test_native_binding_path_query_overlap(method, path, error, lax):
    class WithEdit(RestDispatcher):
        _use_lax_params = lax

        def edit(self, item, *, note=None):
            pass

    controller = WithEdit()
    dispatch = DispatchState(Request.blank(f'{path}?item=1', method=method), controller)
    if lax:
        state = dispatch.resolve()
        assert state.action == controller.edit
        assert state.remainder == ['1']
        assert state.params['item'] == '1'
    else:
        with pytest.raises(error):
            dispatch.resolve()


def test_explicitly_exposed_static_action_keeps_first_argument():
    class WithEcho(RestDispatcher):
        @staticmethod
        def echo(value):
            pass

        def _is_exposed(self, controller, name):
            return name == 'echo' or super()._is_exposed(controller, name)

    controller = WithEcho()
    state = DispatchState(MockRequest('/echo/a'), controller).resolve()
    assert state.action is controller.echo
    assert state.remainder == ['a']
    with pytest.raises(HTTPNotFound):
        DispatchState(MockRequest('/echo'), controller).resolve()


def test_member_put_preserves_legacy_argument_matching():
    class WithPut(RestDispatcher):
        def put(self, user_id, /):
            pass

    with pytest.raises(HTTPBadRequest):
        DispatchState(MockRequest('/1', method='PUT'), WithPut()).resolve()


def test_custom_action_positional_only_member_id():
    class WithPreview(RestDispatcher):
        def preview(self, item, /):
            pass

    with pytest.raises(HTTPNotFound):
        DispatchState(MockRequest('/1/preview'), WithPreview()).resolve()


@pytest.mark.parametrize('method, error', (('GET', HTTPNotFound), ('POST', HTTPBadRequest)))
def test_custom_action_mixed_positional_only_keeps_legacy_matching(method, error):
    class WithEcho(RestDispatcher):
        def echo(self, first, /, second, *, note):
            pass

    request = Request.blank('/echo/a/b?note=value', method=method)
    with pytest.raises(error):
        DispatchState(request, WithEcho()).resolve()


@pytest.mark.parametrize('method, path, error', (
    ('PUT', '/', HTTPMethodNotAllowed),
    ('PATCH', '/', HTTPMethodNotAllowed),
    ('DELETE', '/', HTTPMethodNotAllowed),
    ('POST', '/1', HTTPMethodNotAllowed),
    ('POST', '/1?_method=DELETE', HTTPMethodNotAllowed),
    ('PUT', '/1/orders/5', HTTPMethodNotAllowed),
    ('PATCH', '/1/orders/5', HTTPMethodNotAllowed),
    ('GET', '/1/edit/extra', HTTPNotFound),
    ('POST', '/1/edit/extra', HTTPBadRequest),
    ('GET', '/one/two', HTTPNotFound),
))
def test_user_route_errors(method, path, error):
    with pytest.raises(error):
        DispatchState(Request.blank(path, method=method), UserDispatcher()).resolve()


@pytest.mark.parametrize('method, path', (
    ('GET', '/get'), ('GET', '/delete'), ('GET', '/delete/1'),
    ('GET', '/options'), ('GET', '/post'), ('GET', '/trace'), ('GET', '/propfind'),
    ('GET', '/1/delete'), ('GET', '/1/post'), ('GET', '/1/put'), ('GET', '/1/propfind'),
    ('GET', '/new/delete'), ('POST', '/new/delete'),
    ('GET', '/1/orders/5/delete'), ('POST', '/delete'), ('PUT', '/post'),
    ('PATCH', '/1/delete'), ('DELETE', '/1/put'), ('HEAD', '/1/delete'),
    ('OPTIONS', '/options'),
))
def test_exact_http_verb_handlers_are_not_actions(method, path):
    with pytest.raises(HTTPMethodNotAllowed):
        DispatchState(MockRequest(path, method=method), UserDispatcher()).resolve()


@pytest.mark.parametrize('method, name', (('POST', 'post_delete'), ('GET', 'get_delete')))
@pytest.mark.parametrize('args', ([], ['1']))
def test_explicit_delete_like_actions_are_custom_routes(method, name, args):
    controller = MockDispatcher()
    path = '/' + '/'.join([*args, name])
    state = DispatchState(MockRequest(path, method=method), controller).resolve()
    assert state.action == getattr(controller, name)
    assert state.remainder == args


def test_delete_aliases_are_not_implicit_routes():
    controller = MockDispatcher()
    with pytest.raises(HTTPMethodNotAllowed):
        DispatchState(MockRequest('/1', method='DELETE'), controller).resolve()
    with pytest.raises(HTTPNotFound):
        DispatchState(MockRequest('/1/delete'), controller).resolve()
    state = DispatchState(MockRequest('/delete'), controller).resolve()
    assert state.action == controller.get_one
    assert state.remainder == ['delete']


def test_member_delete_prefers_delete_over_post_delete():
    class WithPostDelete(BodyMethodDispatcher):
        def post_delete(self, item):
            pass

    controller = WithPostDelete()
    state = DispatchState(MockRequest('/1', method='DELETE'), controller).resolve()
    assert state.action == controller.delete
    assert state.remainder == ['1']


def test_absent_mounted_delete_uses_ancestor_default():
    class LegacyUser(RestDispatcher):
        def post_delete(self, user_id):
            pass

    class Root(ObjectDispatcher):
        user = LegacyUser()

        def _default(self, *args):
            pass

    controller = Root()
    state = DispatchState(MockRequest('/user/1', method='DELETE'), controller).resolve()
    assert state.action == controller._default
    assert state.remainder == ['user', '1']


@pytest.mark.parametrize('path, args', (('/', []), ('/1', ['1'])))
def test_exposed_head_overrides_get_on_resources(path, args):
    class WithHead(UserDispatcher):
        def head(self, *args):
            pass

    controller = WithHead()
    state = DispatchState(MockRequest(path, method='HEAD'), controller).resolve()
    assert state.action == controller.head
    assert state.remainder == args
    assert state.http_method == 'head'


@pytest.mark.parametrize('method', ('GET', 'HEAD'))
def test_collection_get_takes_precedence_over_index(method):
    class WithIndex(MockSimpleDispatcher):
        def index(self):
            pass

    controller = WithIndex()
    state = DispatchState(MockRequest('/', method=method), controller).resolve()
    assert state.action == controller.get
    assert state.remainder == []


@pytest.mark.parametrize('method', ('GET', 'HEAD'))
def test_index_is_a_fallback_only_for_collection_get(method):
    class WithIndex(RestDispatcher):
        def index(self, *args):
            pass

    controller = WithIndex()
    state = DispatchState(MockRequest('/', method=method), controller).resolve()
    assert state.action == controller.index
    with pytest.raises(HTTPNotFound):
        DispatchState(MockRequest('/unknown', method=method), controller).resolve()


@pytest.mark.parametrize('name', ('delete', 'post_delete'))
@pytest.mark.parametrize('prefix', ('', '/5'))
def test_a_verb_like_rest_mount_is_traversable(name, prefix):
    class Parent(RestDispatcher):
        def get_one(self, user_id):
            pass

    controller = Parent()
    child = OrdersDispatcher()
    setattr(controller, name, child)
    state = DispatchState(MockRequest(f'{prefix}/{name}/1'), controller).resolve()
    assert state.action == child.get_one
    assert state.remainder == ['1']
    assert state.routing_args == ({'user_id': '5'} if prefix else {})


def test_a_verb_named_mount_keeps_its_own_dispatcher():
    class PlainChild(ObjectDispatcher):
        def delete(self):
            pass

    class Parent(RestDispatcher):
        delete = PlainChild()

    controller = Parent()
    state = DispatchState(MockRequest('/delete/delete'), controller).resolve()
    assert state.controller is controller.delete
    assert state.action == controller.delete.delete
    assert state.remainder == []
