# Windows PowerShell 5.1 pitfalls

The CLI is usually driven from Windows PowerShell 5.1, not PowerShell 7.

- **`ConvertFrom-Json` emits a JSON array as one object.** So
  `python -m mo2cli plugins list --json | ConvertFrom-Json | Where-Object { $_.origin -eq "X" }`
  passes the **whole** list: `$_.origin -eq "X"` on an array is truthy. Then `.name` returns
  every plugin. Wrap it in parentheses:
  `((python -m mo2cli plugins list --json | ConvertFrom-Json) | Where-Object { ... }).name`.
  The trap fed all 67 plugins into a `plugins move` loop and scrambled a real load order.
- **No `&&`, `||` or `?:`.** Use `A; if ($?) { B }`.
- **`git commit -m` with embedded quotes breaks.** Write the message to a file and use
  `git commit -F <file>`.
- **`Set-Content` and `Add-Content` default to the ANSI code page.** Pass `-Encoding utf8`.
- **Long one-liners with nested script blocks** sometimes fail to parse with "An empty pipe
  element is not allowed". Move the logic into a small Python script in the scratchpad and run
  it with `python -I`.
- **Background jobs:** read only the result line you need from a background command's output
  file. A trailing status line in that file breaks `ConvertFrom-Json` on the whole file.
