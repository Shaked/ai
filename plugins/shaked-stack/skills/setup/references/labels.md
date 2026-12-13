# Labels

1. `gh api 'repos/<repo>/labels?per_page=100&page=<n>'` until a page is short (a GET; changes nothing).
2. Match each wanted name (the board config's `owner`, `held`, `parked`, `task`, `epic`) against existing names, ignoring case.
3. For each missing name only: `gh api -X POST 'repos/<repo>/labels' -f name='<name>'`.
4. Never send a PATCH or DELETE, or rename or recolour a label; a name differing only in case already exists.

Without a board, create only the default names.
