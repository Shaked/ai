# Labels

1. `gh api 'repos/<repo>/labels?per_page=100&page=<n>'` until a page is short. This is a GET and changes nothing.
2. Match each wanted name against the existing names, ignoring case. Wanted names are the ones the board config names (`owner`, `held`, `parked`, `task`, `epic`).
3. For each missing name only: `gh api -X POST 'repos/<repo>/labels' -f name='<name>'`.
4. Never send a PATCH or a DELETE. Never rename, recolour or delete a label; a name that differs only in case exists already.

Without a board, create only the default names.
