-- codediff.nvim — THE word-level diff surface (VS Code's actual diff engine,
-- C FFI, prebuilt binary auto-downloaded on first use; needs curl only).
-- Opened via neogit (diff_viewer = "codediff" in neogit.lua) or :CodeDiff.
-- Two-tier highlighting: theme DiffAdd/DiffDelete line washes + auto-derived
-- char-level emphasis (1.4x brighter on dark, 0.92x on light) — tracks
-- colorscheme changes with zero config. `t` toggles side-by-side ↔ inline.
--
-- Consolidation note: this is deliberately the ONLY surface with word-level
-- emphasis, and the ONLY diff/merge/history viewer (diffview is retired).
-- Status buffers (neogit + diffs.nvim), terminal git (delta), and magit show
-- calm line-level washes. <leader>gm resolves conflicts (or opens the
-- working-tree explorer when there are none); <leader>gh is file history
-- (visual: line-range history, git log -L); `git mergetool` opens this too
-- (git/.gitconfig).
return {
  "esmuellert/codediff.nvim",
  -- CodeDiffReview is ours (defined in config below); it's listed here so lazy
  -- stubs it and loads the plugin on first call — the herdr `prefix d` popup
  -- launches with `-c CodeDiffReview`, before any keymap could trigger a load.
  cmd = { "CodeDiff", "CodeDiffReview" },
  keys = {
    { "<leader>gm", "<cmd>CodeDiffReview<cr>", desc = "Codediff: resolve conflicts / working-tree diff" },
    -- <leader>gd — straight to the review explorer (replaces gitsigns'
    -- diffthis on this key; that stays reachable via :Gitsigns diffthis).
    { "<leader>gd", "<cmd>CodeDiff<cr>", desc = "Codediff: review explorer (working tree)" },
    { "<leader>gh", "<cmd>CodeDiff history %<cr>", desc = "Codediff: file history" },
    -- Visual mode: `:` seeds the '<,'> range, which :CodeDiff (range=true)
    -- turns into line-range history — git log -L, "who changed these lines".
    { "<leader>gh", ":CodeDiff history %<cr>", mode = "v", desc = "Codediff: history for selection" },
  },
  opts = {
    diff = {
      -- Default to the inline (vertical stacked / unified) layout; `t`
      -- (toggle_layout) still flips to side-by-side per session. Line wrap is
      -- forced on for this layout only — see the inline-wrap glue in config().
      layout = "inline",
      -- ]c/[c at a file boundary hop to the next/prev file's first/last hunk
      -- (explorer/history mode) instead of wrapping within the file — one key
      -- walks the entire changeset. In-file wrap remains the fallback when
      -- there's no adjacent file; cycle_next_file (default true) wraps the
      -- tour at the last file.
      -- cycle_hunks_across_files = true,
      -- conflict_ours_position stays at its DEFAULT ("right": incoming/theirs
      -- left, current/ours right — VS Code's convention). Do NOT flip it:
      -- codediff's conflict actions are bound to pane SLOTS, not git roles,
      -- so "left" silently inverts accept_current/accept_incoming (verified
      -- empirically; upstream bug).
    },
    highlights = {
      -- Char-level (word) emphasis OFF. codediff auto-derives a brighter char
      -- tier from the DiffAdd/DiffDelete line wash × char_brightness (stock 1.4
      -- dark / 0.92 light). Because a pure-inserted line's every token counts as
      -- an "inner change", that tier boxes EVERY word on inserts, not just
      -- genuinely changed words. char_brightness = 1.0 flattens char to the same
      -- colour as the line wash — no word boxes, calm line-level washes only
      -- (matches the delta/neogit/magit surfaces).
      char_brightness = 1.0,
    },
    -- Default the sidebar to the directory tree instead of the flat file
    -- list; `i` (toggle_view_mode) still flips back to list at runtime.
    explorer = {
      view_mode = "tree",
    },
    history = {
      view_mode = "tree",
    },
    keymaps = {
      -- Conflict keys: SPATIAL semantics (deliberate change from the retired
      -- diffview set) — <leader>ch takes the LEFT pane, <leader>cl the RIGHT,
      -- whatever they contain. In codediff's default layout left = incoming
      -- (theirs), right = current (ours) — VS Code's convention — so this is
      -- the opposite ours/theirs assignment from diffview, but h/l stay
      -- honest to the screen. a=both, n=reset-to-base, j/k=next/prev; caps =
      -- whole file. Two semantic deltas from diffview inherent to codediff:
      -- `ca` is ours+theirs WITHOUT base, and `cn` resets TO BASE rather than
      -- deleting the region. Replaces codediff's ct/co/cb/cx and ]x/[x.
      conflict = {
        accept_incoming = "<leader>ch", -- LEFT pane (theirs, in default layout)
        accept_current = "<leader>cl", -- RIGHT pane (ours, in default layout)
        accept_both = "<leader>ca",
        discard = "<leader>cn", -- keep base
        accept_all_incoming = "<leader>cH",
        accept_all_current = "<leader>cL",
        accept_all_both = "<leader>cA",
        discard_all = "<leader>cN",
        next_conflict = "<leader>cj",
        prev_conflict = "<leader>ck",
        -- <leader>cs (merge tabs only) stages the resolved file and advances —
        -- bound by the merge_stage glue in config(), not by codediff.
      },
      view = {
        -- Verdict keys, aligned with the neogit + gitsigns dialects:
        --   s = stage/unstage whole file (neogit's key; shadows vim's
        --       substitute in the editable pane — accepted, `cl` is the
        --       synonym and editing inside a review tab is rare). Standalone
        --       merge tabs stage on <leader>cs instead — see merge_stage in
        --       config() — so `s` stays native in the editable Result pane.
        --   - = stage hunk, _ = unstage hunk (gitsigns' in-buffer keys)
        -- Auto-advance to the next unreviewed file is NOT done here — it's
        -- wired at the git layer in config() below, so these stay stock.
        toggle_stage = "s",
        stage_hunk = "-",
        unstage_hunk = "_",
      },
    },
  },
  config = function(_, opts)
    -- UPSTREAM RENAMED get_explorer (v4.x turned lifecycle.lua into a
    -- lifecycle/ package exposing get_panel_view instead; the explorer
    -- object itself is unchanged — same tree/git_root/current_file_path/
    -- on_file_select fields). Every explorer access in this file funnels
    -- through here. Warns once on further drift; silent when there is
    -- simply no session. Self-contained (no glue_broke dependency) so it
    -- can sit above everything that uses it.
    local explorer_api_warned = false
    local function session_explorer(tabpage)
      local ok, lc = pcall(require, "codediff.ui.lifecycle")
      if not ok then
        return nil
      end
      if type(lc.get_panel_view) ~= "function" then
        if not explorer_api_warned then
          explorer_api_warned = true
          vim.notify("codediff review glue: explorer accessor changed again (update?); explorer features disabled, see plugins/codediff.lua", vim.log.levels.WARN)
        end
        return nil
      end
      local ok2, view = pcall(lc.get_panel_view, tabpage or vim.api.nvim_get_current_tabpage())
      if not (ok2 and type(view) == "table" and view.tree) then
        return nil
      end
      return view
    end
    -- herdr `prefix d` popup: the whole nvim is disposable, so q anywhere
    -- quits it — the popup dismisses lazygit-style, like the NEOGIT_POPUP /
    -- GIT_QF_POPUP siblings. codediff's own q (tab-close) is
    -- config-disabled so the global map has no buffer-local competition
    -- (codediff re-binds its keys per file-select, so out-binding it is a
    -- losing race — removing its binding is the reliable path). `qa` without
    -- bang: unsaved buffers still block the quit.
    if vim.env.CODEDIFF_POPUP then
      opts.keymaps = opts.keymaps or {}
      opts.keymaps.view = opts.keymaps.view or {}
      opts.keymaps.view.quit = false
      vim.keymap.set("n", "q", "<cmd>qa<cr>", { desc = "Close codediff popup" })
      -- A = ask-the-diff (scripts/.local/bin/diffask) in a floating terminal.
      -- The popup is bare nvim — no herdr client inside — so the herdr
      -- `prefix A` binding can never fire here; this is its in-popup stand-in.
      -- `A` is free real estate in this nvim: every codediff buffer is
      -- non-modifiable, so append is dead anyway. Popup-gated to keep normal
      -- editing sessions' A intact.
      vim.keymap.set("n", "A", function()
        -- Tell diffask which file is on screen so "this file" questions
        -- resolve. The selected file is EXPLICIT STATE on the explorer
        -- instance (render.lua keeps ex.current_file_path via its
        -- on_file_select wrapper; the plugin reads the same field in
        -- view/keymaps.lua) — buffer names can't answer this (staged views
        -- are all codediff:// virtual buffers). Repo-relative, matching
        -- diffask's cwd. PRIVATE internals (lifecycle/current_file_path),
        -- pcall-guarded per this file's degradation contract: a miss means
        -- no focus context, asks still work. setenv so the :terminal child
        -- inherits it; this nvim is a disposable popup, the env leak is
        -- contained.
        local ex = session_explorer(vim.api.nvim_get_current_tabpage())
        vim.fn.setenv("DIFFASK_FILE", ex and ex.current_file_path or nil)
        -- Plain :terminal, deliberately NOT Snacks.terminal: snacks keys
        -- terminals by command and reattaches, so after a diffask exits you
        -- get the dead "[Process exited]" buffer back instead of a fresh
        -- ask — and a stale DIFFASK_FILE with it. Fresh spawn per press.
        vim.cmd("botright vsplit")
        vim.cmd("vertical resize " .. math.floor(vim.o.columns * 0.35))
        vim.cmd("terminal diffask")
        vim.cmd("startinsert")
      end, { desc = "Ask the diff (diffask)" })
    end

    require("codediff").setup(opts)

    -- THE review entry point — used by <leader>gm and by the herdr `prefix d`
    -- popup. Mid-merge it opens the conflict view for the current
    -- file if that one is conflicted, else the first conflicted file (the old
    -- diffview <leader>gm auto-detect); otherwise the working-tree explorer.
    --
    -- The popup routes through here rather than `-c CodeDiff` so a merge lands
    -- straight on the conflict, no file-select step. (The explorer handles
    -- conflicts correctly too, but only side-by-side — see the layout force in
    -- config() below.)
    vim.api.nvim_create_user_command("CodeDiffReview", function()
      local conflicted = vim.fn.systemlist({ "git", "diff", "--name-only", "--diff-filter=U" })
      if vim.v.shell_error ~= 0 then
        conflicted = {}
      end
      if #conflicted == 0 then
        vim.cmd("CodeDiff")
        return
      end
      local root = vim.fn.systemlist({ "git", "rev-parse", "--show-toplevel" })[1]
      local cur = vim.fn.expand("%:p")
      local target
      for _, f in ipairs(conflicted) do
        if root .. "/" .. f == cur then
          target = cur
          break
        end
      end
      target = target or (root .. "/" .. conflicted[1])
      vim.cmd.edit(vim.fn.fnameescape(target))
      vim.cmd("CodeDiff merge " .. vim.fn.fnameescape(target))
    end, { desc = "Codediff: resolve conflicts / working-tree diff" })

    -- Mass-review ergonomics, wired at the GIT LAYER (codediff.core.git) so
    -- every staging path — s (file), - (hunk), explorer toggles — funnels
    -- through, with no keymap races. Three behaviors ride the wrappers:
    --
    -- 0. INSTANT EXPLORER REFRESH: stock codediff never refreshes the
    --    explorer after a stage — the UI update rides its .git fs-event
    --    watcher behind a hardcoded 500ms debounce (explorer/refresh.lua)
    --    that RESTARTS on every event, and the neogit refresh below fires a
    --    volley of git subprocesses that keep restarting it, so the tree
    --    lagged 0.5–1s behind each `s`. Refresh it directly on success; the
    --    watcher's later pass becomes a no-op re-render.
    --
    -- 1. AUTO-ADVANCE: stock staging re-files the entry into the staged
    --    group and the current-file pointer follows it, so `]f` says "last
    --    file" while unreviewed files sit above (the mass-review clunk).
    --    After any successful stage/apply, advance to the next unreviewed
    --    (unstaged/conflicts) file — but only when the current file has
    --    nothing left to review: a partially-staged file stays put for more
    --    `-` picks, and unstaging (which puts the file BACK under review)
    --    naturally stays too.
    --
    -- 2. NEOGIT SYNC: codediff mutates the index via subprocess; neogit's
    --    status buffer doesn't notice and reports nothing staged. Kick
    --    dispatch_refresh() after every index mutation.
    --
    -- DEGRADATION CONTRACT: everything here rides codediff's PRIVATE
    -- internals (core.git functions, explorer refresh/get_all_files,
    -- on_file_select). A plugin update may rename any of them. Every touch
    -- is pcall-guarded so the failure mode is "staging still works, the
    -- sugar (advance / neogit sync) silently stops" — plus a one-time
    -- warning so the breakage is noticed, not mysterious. Run
    -- `verify-review-stack` after :Lazy update.
    local function glue_broke(what)
      vim.notify(
        "codediff review glue: " .. what .. " — plugin internals changed (update?); staging still works, see plugins/codediff.lua",
        vim.log.levels.WARN
      )
    end

    local ok_git, cd_git = pcall(require, "codediff.core.git")
    if not ok_git then
      glue_broke("core.git module missing; auto-advance + neogit sync disabled")
      cd_git = nil
    end

    local function neogit_refresh()
      local ok, neogit = pcall(require, "neogit")
      if ok and neogit.dispatch_refresh then
        pcall(neogit.dispatch_refresh)
      end
    end

    -- vim.schedule: the git-layer callbacks arrive on the event loop, and
    -- refresh() touches nvim APIs (window/tree state) — main loop only.
    local function explorer_refresh()
      vim.schedule(function()
        local ok_lc, lifecycle = pcall(require, "codediff.ui.lifecycle")
        local ok_rf, rf = pcall(require, "codediff.ui.explorer.refresh")
        if not (ok_lc and ok_rf and type(rf.refresh) == "function") then
          if not vim.g.codediff_refresh_warned then
            vim.g.codediff_refresh_warned = true
            glue_broke("instant explorer refresh disabled (staging falls back to the watcher's 500ms debounce)")
          end
          return
        end
        local ex = session_explorer(vim.api.nvim_get_current_tabpage())
        if ex then
          pcall(rf.refresh, ex)
        end
      end)
    end

    local function advance_after(ref_path)
      vim.defer_fn(function()
        local ok, lifecycle = pcall(require, "codediff.ui.lifecycle")
        if not ok then
          return
        end
        local ex = session_explorer(vim.api.nvim_get_current_tabpage())
        if not (ex and ex.tree and ex.git_root) then
          return
        end
        -- git is the truth for "is ref fully reviewed" — the explorer tree
        -- refreshes asynchronously and a stale tree made this check lie
        -- ("stay" on a fully-staged file). The tree is only used below to
        -- pick the NEXT target, where staleness merely affects ordering
        -- (ref itself is excluded explicitly).
        local unstaged = vim.fn.systemlist({ "git", "-C", ex.git_root, "diff", "--name-only", "--", ref_path })
        if #unstaged > 0 then
          return -- file still has working-tree changes: stay for more picks
        end
        local ok_adv, err = pcall(function()
          local all = require("codediff.ui.explorer.refresh").get_all_files(ex.tree)
          local idx = 0
          for i, f in ipairs(all) do
            if f.data.path == ref_path then
              idx = i
            end
          end
          local n = #all
          for step = 1, n do
            local f = all[((idx - 1 + step) % n) + 1]
            if (f.data.group == "unstaged" or f.data.group == "conflicts") and f.data.path ~= ref_path then
              if ex.on_file_select then
                ex.on_file_select(f.data)
              end
              return
            end
          end
          vim.notify("Review queue empty — everything staged", vim.log.levels.INFO)
        end)
        if not ok_adv and not vim.g.codediff_glue_warned then
          vim.g.codediff_glue_warned = true
          glue_broke("auto-advance failed (" .. tostring(err):sub(1, 80) .. ")")
        end
      end, 150)
    end

    -- Wrap a git-layer async fn whose last arg is callback(err, ...): run
    -- `after(...call args...)` only on success.
    local function wrap(fn, after)
      return function(...)
        local args = { ... }
        local cb = args[#args]
        local has_cb = type(cb) == "function"
        local wrapped = function(err, ...)
          if has_cb then
            cb(err, ...)
          end
          if not err then
            after(args)
          end
        end
        args[has_cb and #args or #args + 1] = wrapped
        return fn(unpack(args))
      end
    end

    -- Only wrap functions that still exist under their expected names; warn
    -- once about any that vanished (renamed upstream) instead of erroring.
    local missing = {}
    local function wrap_if_present(name, after)
      if cd_git and type(cd_git[name]) == "function" then
        cd_git[name] = wrap(cd_git[name], after)
      else
        table.insert(missing, name)
      end
    end

    wrap_if_present("stage_file", function(args)
      explorer_refresh()
      neogit_refresh()
      advance_after(args[2]) -- (git_root, rel_path, cb)
    end)
    wrap_if_present("unstage_file", function()
      explorer_refresh()
      neogit_refresh() -- no advance: the file is back under review
    end)
    wrap_if_present("apply_patch", function()
      explorer_refresh()
      neogit_refresh()
      -- Hunk staged/unstaged/discarded: advance iff the current file ended
      -- up fully reviewed (advance_after's still-unstaged check handles the
      -- partial case).
      local ok, lifecycle = pcall(require, "codediff.ui.lifecycle")
      if ok then
        local ex = session_explorer(vim.api.nvim_get_current_tabpage())
        if ex and ex.current_file_path then
          advance_after(ex.current_file_path)
        end
      end
    end)

    if #missing > 0 then
      glue_broke("core.git." .. table.concat(missing, "/") .. " not found; their sugar is disabled")
    end

    -- REVIEWED MARKS (hunk-style touring + stage-the-set). Marks live outside
    -- codediff state: reviewed[root][rel] = worktree hash at mark time, so a
    -- file edited after marking reads stale and rejoins the tour on its own.
    -- `h` toggles the current file (re-marks stale entries instead of
    -- unmarking them), `]r`/`[r` tour unreviewed files, `S` stages every
    -- marked file that still has unstaged changes, then tours on.
    -- Deliberately NOT covered: hunk's `V` (drop-viewed filter — the tour
    -- already skips fresh marks and fully-staged files, so there is nothing
    -- to filter) and `X` (marks are cheap; `h` unmarks). Bound in the panel
    -- FileType autocmd below — these lhs are codediff-free, so unlike the
    -- <Tab> aliases there is no rebind race to ride. No new private-API
    -- surface: git CLI plus the explorer accessors the glue above already uses.
    local reviewed = {}
    local function marks_root(ex)
      local root = ex and ex.git_root
      if not root or root == "" then
        root = vim.fn.systemlist({ "git", "rev-parse", "--show-toplevel" })[1]
      end
      if not root or root == "" then
        return nil, nil
      end
      reviewed[root] = reviewed[root] or {}
      return root, reviewed[root]
    end
    local function git_lines(args)
      local out = vim.fn.systemlist(args)
      if vim.v.shell_error ~= 0 then
        vim.notify("codediff review: " .. table.concat(args, " ") .. " failed: " .. table.concat(out, " "), vim.log.levels.ERROR)
        return nil
      end
      return out
    end
    -- Batch worktree hashes (one subprocess for the whole set, not per file).
    -- hash-object refuses the whole batch over one path that is no file, so a
    -- deleted file or a submodule gets a fixed marker. Returns nil on failure.
    local function work_hashes(root, rels)
      local map, files = {}, {}
      for _, rel in ipairs(rels) do
        local stat = vim.uv.fs_stat(root .. "/" .. rel)
        if stat and stat.type == "file" then
          table.insert(files, rel)
        else
          map[rel] = stat and stat.type or "deleted"
        end
      end
      if #files == 0 then
        return map
      end
      local out = git_lines({ "git", "-C", root, "hash-object", "--", unpack(files) })
      if not out then
        return nil
      end
      for i, rel in ipairs(files) do
        map[rel] = out[i]
      end
      return map
    end
    -- Repo-relative paths with working-tree changes: unstaged UNION untracked
    -- (plain `git diff --name-only` misses new files, which need review most).
    -- Returns nil when git fails.
    local function changed_set(root)
      local set = {}
      for _, cmd in ipairs({
        { "git", "-C", root, "diff", "--name-only" },
        { "git", "-C", root, "ls-files", "--others", "--exclude-standard" },
      }) do
        local out = git_lines(cmd)
        if not out then
          return nil
        end
        for _, p in ipairs(out) do
          if p ~= "" then
            set[p] = true
          end
        end
      end
      return set
    end
    -- Returns nil when the candidates could not be listed.
    local function tour_candidates(ex, root, marks)
      local ok, rf = pcall(require, "codediff.ui.explorer.refresh")
      if not (ok and ex and ex.tree and type(rf.get_all_files) == "function") then
        glue_broke("reviewed-mark tour unavailable")
        return nil
      end
      local ok2, all = pcall(rf.get_all_files, ex.tree)
      if not (ok2 and all) then
        glue_broke("reviewed-mark tour unavailable")
        return nil
      end
      local changed = changed_set(root)
      if not changed then
        return nil
      end
      local rels = {}
      for _, f in ipairs(all) do
        if f.data and (f.data.group == "unstaged" or f.data.group == "conflicts") and changed[f.data.path] then
          table.insert(rels, f.data.path)
        end
      end
      local hashes = work_hashes(root, rels)
      if not hashes then
        return nil
      end
      local cands = {}
      for _, f in ipairs(all) do
        local rel = f.data and f.data.path
        if rel and (f.data.group == "unstaged" or f.data.group == "conflicts")
          and changed[rel] and marks[rel] ~= hashes[rel] then
          table.insert(cands, f)
        end
      end
      return cands
    end
    local function tour(dir)
      local ex = session_explorer()
      local root, marks = marks_root(ex)
      if not (ex and root and marks) then
        return
      end
      local cands = tour_candidates(ex, root, marks)
      if not cands then
        return
      end
      if #cands == 0 then
        vim.notify("Everything reviewed", vim.log.levels.INFO)
        return
      end
      local cur = ex.current_file_path
      local idx = 0
      for i, f in ipairs(cands) do
        if f.data.path == cur then
          idx = i
          break
        end
      end
      local n = #cands
      local pick
      if idx == 0 then
        -- Current file not among the candidates (reviewed or staged): dir=1
        -- starts at the top, dir=-1 at the bottom.
        pick = dir > 0 and cands[1] or cands[n]
      else
        pick = cands[((idx - 1 + dir) % n) + 1]
      end
      if ex.on_file_select then
        ex.on_file_select(pick.data)
      end
    end
    local function toggle_mark()
      local ex = session_explorer()
      local root, marks = marks_root(ex)
      local rel = ex and ex.current_file_path or nil
      if not (root and marks and rel and rel ~= "") then
        return
      end
      local hashes = work_hashes(root, { rel })
      if not hashes then
        return
      end
      if marks[rel] == hashes[rel] then
        marks[rel] = nil
        vim.notify("Unmarked " .. rel, vim.log.levels.INFO)
        return
      end
      marks[rel] = hashes[rel]
      vim.notify("Marked reviewed: " .. rel, vim.log.levels.INFO)
    end
    local function stage_marked()
      local ex = session_explorer()
      local root, marks = marks_root(ex)
      if not (root and marks) then
        return
      end
      local changed = changed_set(root)
      if not changed then
        return
      end
      local targets = {}
      for rel in pairs(marks) do
        if changed[rel] then
          table.insert(targets, rel)
        end
      end
      if #targets == 0 then
        vim.notify("Nothing marked to stage", vim.log.levels.INFO)
        return
      end
      table.sort(targets)
      local out = vim.fn.system({ "git", "-C", root, "add", "--", unpack(targets) })
      if vim.v.shell_error ~= 0 then
        vim.notify("Stage failed: " .. tostring(out):sub(1, 120), vim.log.levels.ERROR)
      else
        vim.notify(("Staged %d marked file(s)"):format(#targets), vim.log.levels.INFO)
      end
      explorer_refresh()
      neogit_refresh()
      advance_after(targets[#targets])
    end

    -- <Tab>/<S-Tab> = next/prev file (diffview muscle memory), as ALIASES of
    -- the stock ]f/[f binds: wrap lifecycle.set_tab_keymap (call-time table
    -- access from view/keymaps.lua, so the shared-module patch survives any
    -- load order) and whenever codediff binds its configured next_file /
    -- prev_file key, bind Tab/S-Tab to the same rhs. Riding the real bind
    -- call means the alias follows codediff's rebind-per-file-select cycle
    -- and its session keymap cleanup for free. Same degradation contract as
    -- the git-layer glue above.
    -- Forward-declared: defined in the panel-fixups section below, used by
    -- the set_tab_keymap wrapper (which only CALLS it at file-select time,
    -- long after config() finished).
    local jump_hunk

    local ok_lc, lifecycle = pcall(require, "codediff.ui.lifecycle")
    local ok_cfg, cd_config = pcall(require, "codediff.config")
    local view_keys = ok_cfg and ((cd_config.options.keymaps or {}).view or {}) or {}
    if ok_lc and type(lifecycle.set_tab_keymap) == "function" and view_keys.next_file and view_keys.prev_file then
      local aliases = {
        [view_keys.next_file] = "<Tab>",
        [view_keys.prev_file] = "<S-Tab>",
      }
      -- set_tab_keymap binds every view key to FOUR buffers — both diff
      -- panes AND the explorer panel (lifecycle/accessors.lua) — so ]c/[c
      -- in the sidebar get diff-buffer semantics there (the cursor walks
      -- the file list instead of jumping hunks). Re-point just the
      -- explorer's copy at the diff window (jump_hunk), from inside the
      -- wrapper so the override lands after codediff's rebind on every
      -- file select — out-binding it from an autocmd is a losing race.
      local hunk_keys = {}
      if view_keys.next_hunk then
        hunk_keys[view_keys.next_hunk] = "Next hunk (in diff)"
      end
      if view_keys.prev_hunk then
        hunk_keys[view_keys.prev_hunk] = "Prev hunk (in diff)"
      end
      local stock_set = lifecycle.set_tab_keymap
      lifecycle.set_tab_keymap = function(tabpage, mode, lhs, rhs, kopts)
        local result = stock_set(tabpage, mode, lhs, rhs, kopts)
        if mode == "n" and aliases[lhs] then
          stock_set(tabpage, mode, aliases[lhs], rhs, kopts)
        end
        if mode == "n" and hunk_keys[lhs] and jump_hunk then
          local ex = session_explorer(tabpage)
          if ex and ex.bufnr and vim.api.nvim_buf_is_valid(ex.bufnr) then
            vim.keymap.set("n", lhs, jump_hunk(lhs), { buffer = ex.bufnr, nowait = true, silent = true, desc = hunk_keys[lhs] })
          end
        end
        return result
      end
    else
      glue_broke("<Tab>/<S-Tab> aliases + sidebar ]c/[c hunk-jump disabled")
    end

    -- HUNK JUMPS LAND NEAR THE TOP, NOT CENTERED. next_hunk/prev_hunk and
    -- the conflict navigators all end in a hardcoded `normal! zz`
    -- (view/navigation.lua, conflict/navigation.lua — no option), which
    -- costs half a screen of forward visibility on every jump. Re-run `zt`
    -- after the stock call — 'scrolloff' keeps context lines above the
    -- hunk. Guarded on the cursor actually moving in the same window:
    -- no-op jumps (no more hunks) and file-boundary hops (render + landing
    -- happen later, async) must not reflow the view. Module-level wrap
    -- works because view/keymaps.lua reads navigation.next_hunk by value
    -- at SESSION setup, long after this config() runs. Initial file-open
    -- landing still centers (that zz lives in a local function inside
    -- inline_view.lua — not reachable without forking the plugin).
    local function land_at_top(mod, fn_names)
      local ok, m = pcall(require, mod)
      if not ok then
        return false
      end
      for _, name in ipairs(fn_names) do
        local stock = m[name]
        if type(stock) ~= "function" then
          return false
        end
        m[name] = function(...)
          local win = vim.api.nvim_get_current_win()
          local before = vim.api.nvim_win_get_cursor(win)[1]
          stock(...)
          if vim.api.nvim_get_current_win() == win and vim.api.nvim_win_get_cursor(win)[1] ~= before then
            vim.cmd("normal! zt")
          end
        end
      end
      return true
    end
    if not (land_at_top("codediff.ui.view.navigation", { "next_hunk", "prev_hunk" })
        and land_at_top("codediff.ui.conflict.navigation", { "navigate_next_conflict", "navigate_prev_conflict" })) then
      glue_broke("hunk jumps re-center instead of landing at the top")
    end

    -- Panel (explorer/history) fixups, all on the same FileType autocmd:
    --
    -- <C-d>/<C-u> scroll the DIFF panes (ports the retired diffview
    -- file-panel scroll_view binds): find the first non-panel, non-floating
    -- window in the tab and act in it; codediff's synchronized scrolling
    -- carries the sibling pane along. (]c/[c hunk jumps reuse the same
    -- in_diff_win/jump_hunk helpers but are bound from the set_tab_keymap
    -- wrapper above — codediff rebinds them on the explorer buffer at every
    -- file select, so an autocmd-time bind loses that race.)
    --
    -- mini.clue triggers: the panels are unlisted nofile buffers, and
    -- mini.clue only auto-installs its <Leader>/g/z triggers in LISTED
    -- buffers — so <leader>gg (and every other leader map) dies with focus
    -- in the sidebar. ensure_buf_triggers() re-installs them buffer-local —
    -- the same fix the neogit-wrap-and-clue autocmd applies to Neogit
    -- buffers (see plugins/neogit.lua); scheduled past codediff's own
    -- nowait binds for the same precedence reason.
    --
    -- g? help: codediff does bind show_help to the explorer (set_tab_keymap
    -- covers it), but only once a diff session exists — bind it here too so
    -- help works from panel creation; after the first file select codediff's
    -- identical-behavior bind takes over. view_keys comes from the <Tab>
    -- alias glue above; if config didn't load, this silently skips (that
    -- glue already warned).
    local PANEL_FTS = { ["codediff-explorer"] = true, ["codediff-history"] = true, ["codediff-help"] = true }
    local function in_diff_win(fn)
      local cur = vim.api.nvim_get_current_win()
      for _, win in ipairs(vim.api.nvim_tabpage_list_wins(0)) do
        if win ~= cur and vim.api.nvim_win_get_config(win).relative == "" then
          local ft = vim.bo[vim.api.nvim_win_get_buf(win)].filetype
          if not PANEL_FTS[ft] then
            vim.api.nvim_win_call(win, fn)
            return
          end
        end
      end
    end
    local function scroll_diff(key)
      local termcode = vim.api.nvim_replace_termcodes(key, true, false, true)
      return function()
        in_diff_win(function()
          vim.cmd("normal! " .. termcode)
        end)
      end
    end
    -- Remapped `normal` on purpose: it runs codediff's buffer-local
    -- next_hunk/prev_hunk binding in the diff buffer (with its
    -- file-boundary hop), not vim's native diff-mode ]c. Assigns the
    -- local forward-declared above the set_tab_keymap wrapper.
    jump_hunk = function(key)
      local termcode = vim.api.nvim_replace_termcodes(key, true, false, true)
      return function()
        in_diff_win(function()
          vim.cmd.normal(termcode)
        end)
      end
    end
    vim.api.nvim_create_autocmd("FileType", {
      pattern = { "codediff-explorer", "codediff-history" },
      group = vim.api.nvim_create_augroup("CodediffPanelScroll", { clear = true }),
      callback = function(args)
        vim.keymap.set("n", "<C-d>", scroll_diff("<C-d>"), { buffer = args.buf, desc = "Scroll the diff down" })
        vim.keymap.set("n", "<C-u>", scroll_diff("<C-u>"), { buffer = args.buf, desc = "Scroll the diff up" })
        -- Reviewed marks (see the section above): explorer/history panels
        -- only, so the diff panes keep native `h`/`S` (substitute in the
        -- editable Result pane) and stock `]`/`[` nav.
        vim.keymap.set("n", "h", toggle_mark, { buffer = args.buf, nowait = true, silent = true, desc = "Toggle reviewed mark" })
        vim.keymap.set("n", "S", stage_marked, { buffer = args.buf, nowait = true, silent = true, desc = "Stage all marked files" })
        vim.keymap.set("n", "]r", function() tour(1) end, { buffer = args.buf, nowait = true, silent = true, desc = "Next unreviewed file" })
        vim.keymap.set("n", "[r", function() tour(-1) end, { buffer = args.buf, nowait = true, silent = true, desc = "Prev unreviewed file" })
        vim.schedule(function()
          if not vim.api.nvim_buf_is_valid(args.buf) then
            return
          end
          local ok, miniclue = pcall(require, "mini.clue")
          if ok then
            miniclue.ensure_buf_triggers(args.buf)
          end
        end)
        if view_keys.show_help then
          vim.keymap.set("n", view_keys.show_help, function()
            local ok, help = pcall(require, "codediff.ui.keymap_help")
            if ok then
              help.toggle(vim.api.nvim_get_current_tabpage())
            end
          end, { buffer = args.buf, desc = "Show keymap help" })
        end
      end,
    })

    -- CLUE TRIGGERS ON THE DIFF PANES. Same root cause as the panel fixup
    -- above — mini.clue installs its <Leader>/g/z triggers only in LISTED
    -- buffers, and every codediff surface is an unlisted nofile buffer, so
    -- leader maps die there. The FileType autocmd covers the sidebar only; the
    -- diff panes inherit the source file's filetype and the help buffer isn't
    -- in that pattern, so both ride the session autocmds instead. Guard is
    -- "this tab has a codediff session AND the buffer is unlisted", which is
    -- exactly the set clue skipped. vim.b marks the buffer so window churn
    -- doesn't re-map on every enter; scheduled past codediff's nowait binds for
    -- the same precedence reason as the panel fix.
    local function ensure_clue(bufnr)
      if not (bufnr and vim.api.nvim_buf_is_valid(bufnr)) or vim.b[bufnr].codediff_clue_ensured then
        return
      end
      if vim.bo[bufnr].buflisted then
        return
      end
      local ok_l, lc = pcall(require, "codediff.ui.lifecycle")
      if not (ok_l and type(lc.get_layout) == "function") or lc.get_layout(vim.api.nvim_get_current_tabpage()) == nil then
        return
      end
      vim.b[bufnr].codediff_clue_ensured = true
      vim.schedule(function()
        if not vim.api.nvim_buf_is_valid(bufnr) then
          return
        end
        local ok, miniclue = pcall(require, "mini.clue")
        if ok then
          pcall(miniclue.ensure_buf_triggers, bufnr)
        end
      end)
    end

    local clue_group = vim.api.nvim_create_augroup("CodediffClueTriggers", { clear = true })
    vim.api.nvim_create_autocmd({ "BufWinEnter", "BufEnter", "WinEnter" }, {
      group = clue_group,
      callback = function(args)
        ensure_clue(args.buf or vim.api.nvim_get_current_buf())
      end,
    })
    vim.api.nvim_create_autocmd("User", {
      pattern = "CodeDiffOpen",
      group = clue_group,
      callback = function()
        for _, win in ipairs(vim.api.nvim_tabpage_list_wins(0)) do
          ensure_clue(vim.api.nvim_win_get_buf(win))
        end
      end,
    })

    -- INLINE WRAP. codediff hardcodes `wrap = false` on every diff pane and has
    -- no option for it (v2.49.2) — it's re-asserted at each render (view/
    -- render.lua, view/inline_view.lua) AND from a lifecycle/session.lua
    -- autocmd on BufWinEnter/BufEnter/WinEnter/FileType, whose own comment says
    -- it exists to undo "ftplugins/autocmds". A plain wrap=true autocmd loses
    -- that race on every window enter, so we re-assert from inside vim.schedule:
    -- the set lands on the next event-loop tick, after codediff's synchronous
    -- wrap=false, regardless of autocmd definition order.
    --
    -- INLINE ONLY, and that restriction is load-bearing. Side-by-side aligns its
    -- panes with scrollbind + filler lines, which assume one screen row per
    -- buffer line; wrap makes a long line eat extra rows in one pane and desyncs
    -- both. Inline has no original_win and no scrollbind at all (it's a single
    -- unified buffer), so there is nothing to desync. `t` back to side-by-side
    -- re-renders with codediff's stock wrap=false and this no-ops.
    --
    -- Same degradation contract as the git-layer glue: get_layout/get_windows
    -- are lifecycle accessors, not guaranteed API. If they vanish, wrap silently
    -- reverts to stock off (warned once) — nothing else breaks.
    local function inline_wrap()
      local ok, lc = pcall(require, "codediff.ui.lifecycle")
      if not ok or type(lc.get_layout) ~= "function" or type(lc.get_windows) ~= "function" then
        if not vim.g.codediff_wrap_warned then
          vim.g.codediff_wrap_warned = true
          glue_broke("inline wrap disabled (lifecycle accessors missing)")
        end
        return
      end
      -- Cheap synchronous bail: get_layout is a table lookup returning nil for
      -- every non-codediff tab, so the global BufEnter/WinEnter hooks below cost
      -- ~nothing. It tests only "does a session exist"; the layout and the
      -- window are resolved inside the schedule instead, against post-render
      -- state — which is also what makes this a no-op when a toggle lands on
      -- side-by-side.
      local tab = vim.api.nvim_get_current_tabpage()
      if lc.get_layout(tab) == nil then
        return
      end
      vim.schedule(function()
        if lc.get_layout(tab) ~= "inline" then
          return
        end
        local _, modified_win = lc.get_windows(tab)
        if modified_win and vim.api.nvim_win_is_valid(modified_win) then
          vim.wo[modified_win].wrap = true
        end
      end)
    end

    local wrap_group = vim.api.nvim_create_augroup("CodediffInlineWrap", { clear = true })
    -- CodeDiffOpen covers open + file-select; the window events cover
    -- session.lua's re-assert guard.
    vim.api.nvim_create_autocmd("User", {
      pattern = "CodeDiffOpen",
      group = wrap_group,
      callback = inline_wrap,
    })
    vim.api.nvim_create_autocmd({ "BufWinEnter", "BufEnter", "WinEnter", "FileType" }, {
      group = wrap_group,
      callback = inline_wrap,
    })

    -- The autocmds above are not enough on their own: the `t` layout toggle
    -- emits NOTHING — no CodeDiffOpen, and no window events either, since it
    -- reuses the current window (verified: zero autocmds fire on side-by-side
    -- -> inline). So re-assert after every inline render entry point too.
    -- create() is ASYNC (an on_ready callback), so it gets its callback wrapped
    -- rather than its return.
    --
    -- (An OptionSet/wrap autocmd is the tempting catch-all here. It does not
    -- work: OptionSet never fires for `vim.wo[win].opt = v` writes — verified,
    -- zero events — only for `:set`.)
    --
    -- Both patches below target module TABLES, whose fields codediff resolves
    -- with a call-time `require(...)` (view/keymaps.lua:591, view/init.lua:63),
    -- so they land regardless of load order — the same property the <Tab> alias
    -- glue above relies on.
    local wrap_missing = {}
    local function patch_after(mod, mod_name, fn_name)
      if not (mod and type(mod[fn_name]) == "function") then
        table.insert(wrap_missing, mod_name .. "." .. fn_name)
        return
      end
      local stock = mod[fn_name]
      mod[fn_name] = function(...)
        local result = stock(...)
        inline_wrap() -- no-ops unless the session's layout is inline
        return result
      end
    end

    local ok_iv, cd_inline = pcall(require, "codediff.ui.view.inline_view")
    cd_inline = ok_iv and cd_inline or nil
    if cd_inline and type(cd_inline.create) == "function" then
      -- Async: assert once the render actually reports ready, not when create returns.
      local stock_create = cd_inline.create
      cd_inline.create = function(session_config, filetype, on_ready)
        return stock_create(session_config, filetype, function(...)
          local result
          if on_ready then
            result = on_ready(...)
          end
          inline_wrap()
          return result
        end)
      end
    else
      table.insert(wrap_missing, "inline_view.create")
    end
    patch_after(cd_inline, "inline_view", "update")
    patch_after(cd_inline, "inline_view", "rerender")
    patch_after(cd_inline, "inline_view", "show_single_file")

    local ok_view, cd_view = pcall(require, "codediff.ui.view")
    patch_after(ok_view and cd_view or nil, "view", "toggle_layout")

    -- The one that actually decides it. Everything above schedules its
    -- re-assert from BEFORE codediff's own deferred render, which then stamps
    -- wrap=false a tick later (inline_view.lua:55, whose neighbouring comment
    -- confirms "this code can run from a scheduled callback"). That write is
    -- executed synchronously right after inline.render_inline_diff() returns,
    -- so a vim.schedule issued from inside a patched render_inline_diff is the
    -- one hook guaranteed to land after it.
    local ok_inl, cd_inl = pcall(require, "codediff.ui.inline")
    patch_after(ok_inl and cd_inl or nil, "inline", "render_inline_diff")

    if #wrap_missing > 0 then
      glue_broke("inline wrap partially disabled (" .. table.concat(wrap_missing, "/") .. " not found)")
    end

    -- CONFLICT SESSIONS ARE ALWAYS SIDE-BY-SIDE. A new session's layout resolves
    -- from config.options.diff.layout BEFORE the explorer knows the first file's
    -- group (view/init.lua get_layout), so the inline default above opens a
    -- conflicted file as a plain HEAD-vs-worktree diff: one pane, no Result
    -- window, no accept keys. The bad render then sticks — re-selecting the same
    -- file returns early at the same-file guard (explorer/render.lua). Force
    -- side-by-side at create() for conflict sessions and for any explorer opened
    -- mid-merge. Session-wide, not per-file: flipping layout on file select
    -- would hand side_by_side.update a one-window inline session. `t` still
    -- toggles within the session.
    local function repo_has_conflicts(git_root)
      if not git_root or git_root == "" then
        return false
      end
      local out = vim.fn.systemlist({ "git", "-C", git_root, "diff", "--name-only", "--diff-filter=U" })
      return vim.v.shell_error == 0 and #out > 0
    end

    -- STAGE FROM THE MERGE VIEW (<leader>cs). codediff binds view.toggle_stage
    -- only under is_explorer_mode, and its handler resolves the file through the
    -- explorer's current_file_path — so the standalone view <leader>gm opens has
    -- no way to mark a resolution done. Writing the Result pane alone leaves the
    -- index unmerged (UU) and the panes re-read the same :1/:2/:3 stages, which
    -- reads as "the conflicts came back". Write the Result buffer, git add, then
    -- advance to the next conflicted file or close.
    --
    -- NOT `s` (the explorer's stage key): set_tab_keymap binds tab-wide, and the
    -- Result pane is modifiable — it is the one review surface where hand-editing
    -- is expected, so `s` stays native substitute there. <leader>cs joins the
    -- <leader>c* conflict cluster: same hand, staging the resolution.
    local MERGE_STAGE_KEY = "<leader>cs"
    local function merge_stage(tabpage)
      local ok_l, lc = pcall(require, "codediff.ui.lifecycle")
      if not (ok_l and cd_git) then
        glue_broke("merge-view staging unavailable")
        return
      end
      local sess = lc.get_session(tabpage)
      local rel = sess and sess.modified and sess.modified.relative
      if not (sess and sess.git_root) or not rel or rel == "" then
        return
      end
      -- Unresolved regions keep their BASE text — codediff strips the markers
      -- when it seeds the Result buffer — so "are we done" can only be asked of
      -- the conflict tracker, never of the buffer text.
      local ok_tr, tracking = pcall(require, "codediff.ui.conflict.tracking")
      if ok_tr then
        local active = 0
        for _, block in ipairs(lc.get_conflict_blocks(tabpage) or {}) do
          if tracking.is_block_active(sess, block) then
            active = active + 1
          end
        end
        if active > 0 then
          vim.notify(active .. " conflict(s) still unresolved — <leader>cj to jump", vim.log.levels.WARN)
          return
        end
      end
      -- noautocmd: format-on-save would rewrite lines outside the resolution
      -- (codediff's own writes take the same precaution, view/keymaps.lua).
      local result_bufnr = lc.get_result(tabpage)
      if result_bufnr and vim.api.nvim_buf_is_valid(result_bufnr) and vim.bo[result_bufnr].modified then
        vim.api.nvim_buf_call(result_bufnr, function()
          vim.cmd("silent noautocmd write")
        end)
      end
      cd_git.stage_file(sess.git_root, rel, function(err)
        vim.schedule(function()
          if err then
            vim.notify("Stage failed: " .. tostring(err), vim.log.levels.ERROR)
            return
          end
          local remaining = vim.fn.systemlist({ "git", "-C", sess.git_root, "diff", "--name-only", "--diff-filter=U" })
          local more = vim.v.shell_error == 0 and #remaining > 0
          pcall(lc.close, tabpage)
          if more then
            vim.cmd("CodeDiffReview")
          else
            vim.notify("All conflicts staged — commit to finish the merge", vim.log.levels.INFO)
          end
        end)
      end)
    end

    if ok_view and type(cd_view.create) == "function" then
      local stock_view_create = cd_view.create
      cd_view.create = function(session_config, filetype, on_ready)
        local sc = session_config
        if sc and not sc.layout and (sc.conflict or (sc.explorer_data and repo_has_conflicts(sc.git_root))) then
          sc.layout = "side-by-side"
        end
        local is_merge = sc and sc.conflict and sc.mode == "standalone"
        return stock_view_create(sc, filetype, function(...)
          local result
          if on_ready then
            result = on_ready(...)
          end
          if is_merge and ok_lc and type(lifecycle.set_tab_keymap) == "function" then
            local tab = vim.api.nvim_get_current_tabpage()
            lifecycle.set_tab_keymap(tab, "n", MERGE_STAGE_KEY, function()
              merge_stage(tab)
            end, { desc = "Stage resolution, then next conflict" })
          end
          return result
        end)
      end
    else
      glue_broke("conflict layout force + merge-view `s` disabled (view.create not found)")
    end
  end,
}
