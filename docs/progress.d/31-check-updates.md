### 2027-01-01 (Asia/Jerusalem) · Study Engine

Added a Folio section at the top of Settings that shows the version serving the open page and a Check for updates button. The check fetches `sw.js` without caching and calls the service worker's `update()`; registration now uses `updateViaCache: 'none'`. It reports checking, up to date, new version ready, or that the server can't be reached.

Folio's existing service worker still activates new versions by itself and claims open pages. The settings control therefore remembers the version of the page that is open, and offers Reload even when the new worker has already activated. If a worker is waiting, Reload asks it to skip waiting and reloads after `controllerchange`. Before reloading, Folio saves pending marks and reading position. Nothing clears the library or its caches.

Folio also checks silently when it becomes visible or focused again (at most once a minute) and when it comes back online. It never reloads automatically. `?dev` still disables the service worker.
