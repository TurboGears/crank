Crank
==============

.. image:: https://travis-ci.org/TurboGears/crank.png
    :target: https://travis-ci.org/TurboGears/crank

.. image:: https://coveralls.io/repos/TurboGears/crank/badge.png
    :target: https://coveralls.io/r/TurboGears/crank

Generalized Object based Dispatch mechanism for use across frameworks.

License
-----------

Crank is licensed under an MIT-style license (see LICENSE.txt).
Other incorporated projects may be licensed under different licenses.
All licenses allow for non-commercial and commercial use.

ChangeLog
--------------

0.10.0
~~~~~~

- Breaking: REST resource handlers are selected by HTTP method and URL shape.
  POST creates at the collection URL; PUT, PATCH, and DELETE target a member.
  HEAD follows GET unless the controller defines an exposed ``head`` handler.
- OPTIONS preflight requests now reach an exposed ``options()`` handler before
  named-route resolution, restoring the 0.9.x CORS preflight contract.
- Supported REST method names (GET, HEAD, OPTIONS, POST, PUT, PATCH, and DELETE)
  are reserved in URL action positions and return 405 even without a handler.
  Child controller mounts may still use these names. Implicit verb-prefixed
  routing and the ``post_delete`` and ``get_delete`` fallbacks are gone.
  Explicitly exposed verb-prefixed names still work as custom routes, subject
  to the application's allowed-method rules.
- This breaks REST routes used by the deprecated tgext.crud and tgext.admin
  extensions. Plain object dispatch is unchanged.

0.9.0
~~~~~

- Codebase modernized, dropped Python 2 support (now requires Python >= 3.10)
- Raise Bad Request on missing REST parameters

0.8.1
~~~~~

- Improved support for decorated functions that provide ``__wrapped__``.

0.8.0
~~~~~

- New DispatchState api ( See http://turbogears.readthedocs.io/en/tg2.3.8/reference/classes.html#crank.dispatchstate.DispatchState )
- Support for flattening function arguments through ``crank.utils.flatten_arguments``
- ``crank.utils.remove_argspec_params_from_params`` deprecated

0.7.3
~~~~~~~~~~~~~

- Add initial support for Python 3.5

0.7.2
~~~~~~~~~~~~~

- Fix issue with parameters with ``None`` value when preparing positional arguments for dispatch.

0.7.1
~~~~~~~~~~~~~

- Fix issue that in some cased caused ``_lookup`` to not be called for ``RestDispatcher``
- Speedup permission checks, in some conditions they were performed twice
- Python 3.4 is now officially supported
