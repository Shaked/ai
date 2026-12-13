# Labels

1. `gh api 'repos/<repo>/labels?per_page=100&page=<n>'` until a page is short. This is a GET and changes nothing.
2. Match each wanted name (the board config's `owner`, `held`, `parked`, `task`, `epic`) against the existing names, ignoring case.
3. For each missing name only: `gh api -X POST 'repos/<repo>/labels' -f name='<name>'`.
4. Never send a PATCH or a DELETE; never rename, recolour or delete a label. A name differing only in case exists already.

Without a board, create only the default names.
