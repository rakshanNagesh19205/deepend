---
description: Update progress.md, review.md, and the Notion portfolio. Pushes only pages that changed.
argument-hint: "[course]"
---
Follow the deepend tutor rules (the `deepend:tutor` skill, or CLAUDE.md in an older workspace). Work in this session, from any folder. Run deepend commands as `deepend ...`. If the shell says "command not found", run `bash "${CLAUDE_PLUGIN_ROOT}/bin/deepend" ...` instead, for this and every later deepend command. Each course has its own folder: `deepend where <course>` prints it. Add `--home "<that folder>"` to deepend commands for the course, and use that folder for every path below.

Arguments: $ARGUMENTS

If a course is named in the arguments (the "Sync to Notion" button on a reading page copies it), use that course's folder for `--home`. If a module is named after it (for example `m03`), run step 1 as `deepend notion render --lesson m03`, so that lesson goes to Notion before it is done.

Lessons go to Notion by themselves when their module is done (the check mark): `finish_module` returns `notion_sync`, and you run this command at once.

1. Run `deepend notion render`. It writes `progress.md`, `review.md`, and every page to `notion/*.md`, and prints a JSON list `todo` of pages that are new or changed. Unchanged pages are not listed: do not touch them.
2. If no Notion MCP server is connected: stop here. Say "Local files updated."
3. If `todo` is empty: say "Notion is up to date." and stop.
4. Work through `todo` in order. Parents always come before children.
   - `key: root` with `action: create`: search Notion for a page titled "Deepend Learning". If one exists, use it (store its id with `set-id root`). If not, create it at the top level of the workspace. Every course page goes inside this page.
   - `<course>.dashboard`: one page per course, inside "Deepend Learning". The Projects and Notes databases and the Review page go inside the dashboard.
   - `kind: page`: create or update a page with the given `title`, under the parent. The body is the content of the `file`, exactly. Do not rewrite it.
   - `kind: database`: create a database with the given `title` and `schema` (property name → type) under the parent page. On `update`, change nothing but the title.
   - `kind: row`: create or update a row in the parent database: `title` is the Name, `properties` are the other columns, and the page body is the content of `file`.
   - `parent` is a key. Find its id in `notion_ids.json` (keys like `root`, `<course>.dashboard`, `<course>.projects_db`).
5. After each create, store the new id at once: `deepend notion set-id <key> <id>`.
6. When all items are pushed, run `deepend notion mark-synced`. If some failed, run it with only the keys that worked, comma separated.
7. Report in one line: "<n> pages updated in Notion."
