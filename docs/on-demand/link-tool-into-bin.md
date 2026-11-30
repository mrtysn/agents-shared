# `~/bin` links come from `links.txt`

**Do not link a tool into `~/bin` with `ln`.** Add
`<name>  <path relative to $DEV_ROOT>` to `tools/links.txt`,
run `tools/install.sh`, and commit the line. Give the script
a `# DESC: <one-liner>` in its first 20 lines.
