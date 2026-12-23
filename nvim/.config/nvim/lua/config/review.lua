-- Claude review-comment feature. Independent of any plugin: it writes entries
-- to ~/.claude/claude-comments.md and exposes :ClaudeReviewComment plus
-- preview keymaps.

-- codediff's ORIGINAL pane holds a virtual buffer named
-- codediff:///<git-root>///<revision>/<path> (codediff/core/virtual_file.lua),
-- so it fails the is_file() guard below. The three components are recoverable,
-- which is enough to file the comment against the real file on disk.
--
-- Only that pane needs this. The MODIFIED pane of a working-tree diff is the
-- real file buffer at its real path (helpers.lua treats nil/"WORKING" as
-- non-virtual), and the inline view renders extmarks onto that same buffer
-- rather than creating one — both already satisfy the guard.
--
-- Returns nil for anything else, including codediff being absent entirely.
local function resolve_codediff_url(bufname)
  if not bufname:match("^codediff://") then
    return nil
  end
  local ok, virtual_file = pcall(require, "codediff.core.virtual_file")
  if not ok then
    return nil
  end
  local git_root, revision, filepath = virtual_file.parse_url(bufname)
  if not (git_root and filepath) then
    return nil
  end
  return vim.fn.fnamemodify(git_root .. "/" .. filepath, ":p"), revision
end

-- Returns abs_path, revision. `revision` is non-nil only for a comment left on
-- a codediff original pane, where the line number is the PRE-change one and the
-- caller must say so in the entry.
local function resolve_abs_path()
  local buf = require("util.buf")
  local bufname = buf.name()

  if bufname then
    local codediff_path, revision = resolve_codediff_url(bufname)
    if codediff_path then
      return codediff_path, revision
    end
  end

  -- is_file() BEFORE the nil check: a special buffer has a name, it just isn't
  -- a file. Neogit sets its status buffer's name to "NeogitStatus"
  -- (neogit/buffers/status/init.lua), which sails past the nil check and then
  -- gets repo-root-prefixed into "<repo>/NeogitStatus" — silently filing the
  -- comment against a path that doesn't exist, at a line number taken from the
  -- status buffer rather than any file. Same for quickfix. Bail loudly instead.
  if not buf.is_file() then
    vim.notify("Review comments need a real file buffer", vim.log.levels.WARN)
    return nil
  end
  if not bufname then
    vim.notify("Buffer has no file name", vim.log.levels.WARN)
    return nil
  end
  local abs_path = bufname
  if not abs_path:match("^/") then
    local repo_root = require("util.git").root()
    abs_path = (repo_root or vim.fn.getcwd()) .. "/" .. abs_path
  end
  return vim.fn.fnamemodify(abs_path, ":p")
end

local function write_review_entry(line_ref, snippet_lines)
  local abs_path, revision = resolve_abs_path()
  if not abs_path then
    return
  end

  vim.ui.input({ prompt = "Review comment: " }, function(input)
    if not input or input == "" then
      return
    end

    -- The path is right but the line number is not: it indexes the file as of
    -- `revision`, and the agent will read the working-tree copy. Say so in the
    -- body rather than filing a silently-misaligned line.
    if revision then
      input = string.format("(line %s is as of %s — locate by content, not by line number)\n\n%s", line_ref, revision, input)
    end

    local claude_dir = vim.uv.os_homedir() .. "/.claude"
    vim.fn.mkdir(claude_dir, "p")

    local comments_path = claude_dir .. "/claude-comments.md"
    local timestamp = os.date("!%Y-%m-%dT%H:%M:%SZ")

    local entry
    if snippet_lines then
      local ft = vim.bo.filetype
      local fence_open = "````" .. ft
      local fence_close = "````"
      local snippet = table.concat(snippet_lines, "\n")
      entry = string.format(
        "## %s:%s\n%s\n\n%s\n%s\n%s\n\n%s\n\n---\n\n",
        abs_path,
        line_ref,
        timestamp,
        fence_open,
        snippet,
        fence_close,
        input
      )
    else
      entry = string.format("## %s:%s\n%s\n\n%s\n\n---\n\n", abs_path, line_ref, timestamp, input)
    end

    local fh = io.open(comments_path, "a")
    if not fh then
      vim.notify("Failed to open " .. comments_path, vim.log.levels.ERROR)
      return
    end
    fh:write(entry)
    fh:close()

    vim.notify("Comment saved to ~/.claude/claude-comments.md")
  end)
end

local function leave_review_comment_normal()
  local line_ref = tostring(vim.fn.line("."))
  write_review_entry(line_ref, nil)
end

local function leave_review_comment_range(line1, line2)
  local line_ref
  if line1 == line2 then
    line_ref = tostring(line1)
  else
    line_ref = line1 .. "-" .. line2
  end
  local snippet_lines = vim.api.nvim_buf_get_lines(0, line1 - 1, line2, false)
  write_review_entry(line_ref, snippet_lines)
end

vim.api.nvim_create_user_command("ClaudeReviewComment", function(args)
  if args.range == 0 then
    leave_review_comment_normal()
  else
    leave_review_comment_range(args.line1, args.line2)
  end
end, { range = true, desc = "Leave Claude review comment" })

local function preview_review_comments()
  local comments_path = vim.uv.os_homedir() .. "/.claude/claude-comments.md"
  local fh = io.open(comments_path, "r")
  if not fh then
    vim.notify("No pending Claude review comments", vim.log.levels.INFO)
    return
  end
  local content = fh:read("*a")
  fh:close()

  if not content or content == "" then
    vim.notify("No pending Claude review comments", vim.log.levels.INFO)
    return
  end

  local repo_root = require("util.git").root()

  local entries = {}
  local current = {}
  for line in (content .. "\n"):gmatch("([^\n]*)\n") do
    if line:match("^## ") then
      if #current > 0 then
        entries[#entries + 1] = table.concat(current, "\n")
      end
      current = { line }
    else
      current[#current + 1] = line
    end
  end
  if #current > 0 then
    entries[#entries + 1] = table.concat(current, "\n")
  end

  local filtered = {}
  for _, entry in ipairs(entries) do
    local header = entry:match("^## ([^\n]+)")
    if header then
      local path = header:match("^(.-):%S+$") or header
      if not repo_root or path:sub(1, #repo_root) == repo_root then
        filtered[#filtered + 1] = entry
      end
    end
  end

  local lines = {}
  if repo_root then
    lines[#lines + 1] = "# Claude Review Comments — " .. repo_root
  else
    lines[#lines + 1] = "# Claude Review Comments"
  end
  lines[#lines + 1] = ""

  if #filtered == 0 then
    local label = repo_root and ("# No pending comments in " .. repo_root) or "# No pending comments"
    lines = { label }
  else
    for _, entry in ipairs(filtered) do
      for line in (entry .. "\n"):gmatch("([^\n]*)\n") do
        lines[#lines + 1] = line
      end
      lines[#lines + 1] = ""
    end
  end

  require("util.scratch").open({
    name = "ClaudeReview",
    lines = lines,
    filetype = "markdown",
  })
end

vim.keymap.set("n", "<leader>cc", "<cmd>ClaudeReviewComment<cr>", { desc = "Leave Claude review comment" })
-- `:` (not `<cmd>`) so vim auto-inserts `'<,'>` as the range before executing
vim.keymap.set("v", "<leader>cc", ":ClaudeReviewComment<cr>", { desc = "Leave Claude review comment" })
vim.keymap.set("n", "<leader>cp", preview_review_comments, { desc = "Preview pending Claude review comments" })
