-- theme-sync — keep nvim in sync with the rendered active theme written by
-- `theme-mode` (scripts/.local/bin/theme-mode):
--   ~/.cache/theme-nvim.json   rendered family+mode config from the active palette file
--   ~/.cache/theme-mode        "dark" | "light"
--   ~/.cache/theme-family      family name
-- Polled (~1s) with libuv fs_poll, so `theme-mode use <family>` or a prefix T
-- toggle from herdr flips every running instance with no sockets to manage.
-- <leader>ut shells out to the same script, so a toggle from nvim flips every
-- consumer too — one source of truth, all ways.

local M = {}

local MODE_FILE = vim.env.HOME .. "/.cache/theme-mode"
local FAMILY_FILE = vim.env.HOME .. "/.cache/theme-family"
local NVIM_FILE = vim.env.HOME .. "/.cache/theme-nvim.json"
local DEFAULT_FAMILY = "dredge"

-- Fallback used only if ~/.cache/theme-nvim.json does not exist yet on a fresh machine.
local FALLBACK_CONFIG = {
  family = DEFAULT_FAMILY,
  mode = "dark",
  scheme = "dredge",
  colors_name = "dredge",
  own_comment_contrast = true,
  own_picker_dir_schemes = { "dredge" },
  accents = { heading1 = "#b4870e", heading = "#b4870e", bullet = "#858990" },
}

-- alpha-blend two hex colours (a = share of c1).
local function blend(c1, c2, a)
  local out = {}
  for i = 2, 6, 2 do
    local v = tonumber(c1:sub(i, i + 1), 16) * a + tonumber(c2:sub(i, i + 1), 16) * (1 - a)
    out[#out + 1] = string.format("%02x", math.floor(v + 0.5))
  end
  return "#" .. table.concat(out)
end

local applied ---@type string|nil  last family+mode we set, to skip redundant reloads

local function read_state(path)
  local f = io.open(path, "r")
  if not f then
    return nil
  end
  local raw = f:read("l") or ""
  f:close()
  return (raw:gsub("%s+", ""))
end

local function normalize_mode(mode)
  return mode == "light" and "light" or "dark"
end

local function read_nvim_config()
  local f = io.open(NVIM_FILE, "r")
  if not f then
    return FALLBACK_CONFIG
  end
  local raw = f:read("*a") or ""
  f:close()
  local ok, decoded = pcall(vim.json.decode, raw)
  if ok and type(decoded) == "table" and decoded.scheme then
    return decoded
  end
  return FALLBACK_CONFIG
end

function M.read_state()
  local cfg = read_nvim_config()
  local family = read_state(FAMILY_FILE) or cfg.family or DEFAULT_FAMILY
  local mode = normalize_mode(read_state(MODE_FILE) or cfg.mode)
  return family, mode
end

local function apply_pre(cfg)
  if type(cfg.globals) == "table" then
    for k, v in pairs(cfg.globals) do
      vim.g[k] = v
    end
  end
  if type(cfg.setup) == "table" and cfg.setup.module then
    local setup = cfg.setup
    local opts = {}
    if type(setup.opts) == "table" then
      for k, v in pairs(setup.opts) do
        opts[k] = v
      end
    end
    if type(setup.diff_blend) == "table" then
      local db = setup.diff_blend
      if db.kind == "fn" then
        opts[db.key] = function(hl)
          for group, pair in pairs(db.rules) do
            hl[group] = { bg = blend(pair[1], db.bg, pair[2]) }
          end
        end
      else
        local groups = {}
        for group, pair in pairs(db.rules) do
          groups[group] = { bg = blend(pair[1], db.bg, pair[2]) }
        end
        opts[db.key] = groups
      end
    end
    require(setup.module).setup(opts)
  end
end

local function apply_post(cfg)
  if type(cfg.post) ~= "table" then
    return
  end
  if cfg.post.strip_ground_bg then
    local normal = vim.api.nvim_get_hl(0, { name = "Normal", link = false })
    local keeps_bg = { Normal = true, NormalNC = true }
    for name, spec in pairs(vim.api.nvim_get_hl(0, {})) do
      local paints_ground = spec.bg == normal.bg and not spec.reverse
      if paints_ground and not keeps_bg[name] then
        spec.bg = nil
        spec.ctermbg = nil
        vim.api.nvim_set_hl(0, name, spec)
      end
    end
    vim.api.nvim_set_hl(0, "@variable", {})
    vim.api.nvim_set_hl(0, "NormalFloat", { fg = normal.fg, bg = normal.bg })
    local border = vim.api.nvim_get_hl(0, { name = "LineNr", link = false })
    vim.api.nvim_set_hl(0, "FloatBorder", { fg = border.fg, bg = normal.bg })
    vim.api.nvim_set_hl(0, "FloatTitle", { fg = normal.fg, bg = normal.bg })
    vim.api.nvim_set_hl(0, "WinBar", { fg = normal.fg })
    vim.api.nvim_set_hl(0, "WinBarNC", { fg = border.fg })
  end
  if type(cfg.post.on_ground) == "table" then
    local ln = cfg.post.on_ground.line_number
    local ground = cfg.post.on_ground.ground
    vim.api.nvim_set_hl(0, "LineNr", { fg = ln })
    local on_ground = { "NormalFloat", "FloatTitle", "Pmenu", "PmenuSbar", "TabLine", "TabLineFill" }
    for _, name in ipairs(on_ground) do
      local spec = vim.api.nvim_get_hl(0, { name = name, link = false })
      spec.bg = ground
      vim.api.nvim_set_hl(0, name, spec)
    end
    vim.api.nvim_set_hl(0, "FloatBorder", { fg = ln, bg = ground })
  end
end

-- Markdown heading + bullet colours.
local function set_headings(a)
  local hl = vim.api.nvim_set_hl
  local n = vim.api.nvim_get_hl(0, { name = "Normal", link = false })
  local bg = n.bg and string.format("#%06x", n.bg)
  for i = 1, 6 do
    local fg = i == 1 and a.heading1 or a.heading
    hl(0, "@markup.heading." .. i .. ".markdown", { fg = fg, bold = true })
    if bg then
      hl(0, "RenderMarkdownH" .. i .. "Bg", { bg = blend(fg, bg, 0.12) })
    end
  end
  hl(0, "RenderMarkdownBullet", { fg = a.bullet or a.heading })
end

-- Prose reading calm.
local function set_prose()
  local hl = vim.api.nvim_set_hl
  local n = vim.api.nvim_get_hl(0, { name = "Normal", link = false })
  local fg = n.fg and string.format("#%06x", n.fg)
  local bg = n.bg and string.format("#%06x", n.bg)
  local rules = {
    ["@markup.strong.markdown_inline"] = { bold = true },
    ["@markup.italic.markdown_inline"] = { italic = true },
    ["@markup.quote.markdown"] = { italic = true },
    ["@markup.link.markdown_inline"] = { underline = true },
    ["@markup.link.label.markdown_inline"] = { underline = true },
    ["@markup.link.url.markdown_inline"] = { link = "Comment" },
    ["@markup.list.markdown"] = { link = "Comment" },
  }
  if fg and bg then
    rules["@markup.raw.markdown_inline"] = { fg = fg, bg = blend(fg, bg, 0.12) }
    rules.RenderMarkdownCodeInline = { link = "@markup.raw.markdown_inline" }
    rules.RenderMarkdownCode = { bg = blend(fg, bg, 0.07) }
  end
  for group, spec in pairs(rules) do
    hl(0, group, spec)
  end
end

-- gitsigns word-diff readability.
local function set_word_diff()
  local hl = vim.api.nvim_set_hl
  local function bg_of(name)
    return vim.api.nvim_get_hl(0, { name = name, link = false }).bg
  end
  local fg = vim.api.nvim_get_hl(0, { name = "Normal", link = false }).fg
  local change_bg = bg_of("GitSignsChangeLn") == bg_of("DiffAdd") and bg_of("DiffAdd") or bg_of("DiffText")
  hl(0, "GitSignsChangeLnInline", { fg = fg, bg = change_bg, bold = true })
  hl(0, "GitSignsAddLnInline", { fg = fg, bg = bg_of("DiffAdd"), bold = true })
  hl(0, "GitSignsDeleteLnInline", { fg = fg, bg = bg_of("DiffDelete"), bold = true })
end

local function set_diff_washes()
  local normal = vim.api.nvim_get_hl(0, { name = "Normal", link = false })
  if not normal.bg then
    return
  end
  local ground = string.format("#%06x", normal.bg)
  for _, group in ipairs({ "DiffAdd", "DiffDelete", "DiffChange" }) do
    local row = vim.api.nvim_get_hl(0, { name = group, link = false })
    if row.bg and row.fg == normal.bg then
      local block = string.format("#%06x", row.bg)
      vim.api.nvim_set_hl(0, group, { bg = blend(block, ground, 0.2) })
    end
  end
end

local function luminance(c)
  local l = {}
  for i = 2, 6, 2 do
    local v = tonumber(c:sub(i, i + 1), 16) / 255
    l[#l + 1] = v <= 0.03928 and v / 12.92 or ((v + 0.055) / 1.055) ^ 2.4
  end
  return 0.2126 * l[1] + 0.7152 * l[2] + 0.0722 * l[3]
end

local function contrast(a, b)
  local la, lb = luminance(a), luminance(b)
  return (math.max(la, lb) + 0.05) / (math.min(la, lb) + 0.05)
end

local function set_comment_floor()
  local function get(name, link)
    return vim.api.nvim_get_hl(0, { name = name, link = link })
  end
  local function hex(n)
    return n and string.format("#%06x", n)
  end
  local fg = hex(get("Normal", false).fg)
  local grounds = {}
  for _, name in ipairs({ "Normal", "DiffAdd", "DiffDelete", "DiffChange" }) do
    grounds[#grounds + 1] = hex(get(name, false).bg)
  end
  if not (fg and grounds[1]) then
    return
  end
  local function worst(c)
    local w = math.huge
    for _, g in ipairs(grounds) do
      w = math.min(w, contrast(c, g))
    end
    return w
  end
  local done = {}
  for _, name in ipairs({ "Comment", "@comment", "@comment.documentation", "SpecialComment" }) do
    local spec = get(name, true)
    while spec.link and spec.link:lower():find("comment") do
      name, spec = spec.link, get(spec.link, true)
    end
    local c = hex(spec.fg)
    if c and not spec.link and not done[name] then
      done[name] = true
      local t = 0
      while t < 1 and worst(blend(fg, c, t)) < 4.5 do
        t = t + 0.01
      end
      spec.fg = blend(fg, c, math.min(t, 1))
      vim.api.nvim_set_hl(0, name, spec)
    end
  end
end

local function set_org_agenda()
  local links = {
    ["@org.agenda.scheduled"] = "Normal",
    ["@org.agenda.scheduled_past"] = "WarningMsg",
    ["@org.agenda.deadline.upcoming"] = "WarningMsg",
    ["@org.agenda.deadline"] = "ErrorMsg",
  }
  for group, target in pairs(links) do
    vim.api.nvim_set_hl(0, group, { link = target })
  end
end

local function set_dashboard()
  local links = {
    Key = "Function",
    Icon = "Function",
    Desc = "Normal",
    File = "Normal",
    Dir = "LineNr",
    Todo = "DiagnosticWarn",
  }
  for group, target in pairs(links) do
    vim.api.nvim_set_hl(0, "SnacksDashboard" .. group, { link = target })
  end
end

local function scheme_owns_picker_dir(cfg)
  for _, cname in ipairs(cfg.own_picker_dir_schemes or {}) do
    if cname == vim.g.colors_name then
      return true
    end
  end
  return false
end

local function set_picker(cfg)
  local target = "Comment"
  local groups = { "Dir", "PathHidden", "PathIgnored", "Totals" }
  if scheme_owns_picker_dir(cfg) then
    target = "SnacksPickerDir"
    groups = { "PathHidden", "PathIgnored", "Totals" }
  end
  for _, group in ipairs(groups) do
    vim.api.nvim_set_hl(0, "SnacksPicker" .. group, { link = target })
  end
end

local function set_transparent()
  local groups = { "Normal", "NormalNC", "SignColumn", "LineNr", "FoldColumn", "EndOfBuffer" }
  for _, name in ipairs(groups) do
    local spec = vim.api.nvim_get_hl(0, { name = name, link = false })
    spec.bg = nil
    spec.ctermbg = nil
    vim.api.nvim_set_hl(0, name, spec)
  end
end

local function apply_overrides()
  local cfg = read_nvim_config()
  local own_scheme = vim.g.colors_name == (cfg.colors_name or cfg.scheme)
  if own_scheme and cfg.accents then
    set_headings(cfg.accents)
  end
  if own_scheme then
    apply_post(cfg)
  end
  set_diff_washes()
  set_word_diff()
  if not (own_scheme and cfg.own_comment_contrast) then
    set_comment_floor()
  end
  set_org_agenda()
  set_dashboard()
  set_picker(cfg)
  set_prose()
  if own_scheme then
    set_transparent()
  end
end

function M.apply(family, mode, force)
  local cfg = read_nvim_config()
  family = family or cfg.family or DEFAULT_FAMILY
  mode = normalize_mode(mode or cfg.mode)
  local key = family .. "/" .. mode .. "/" .. (cfg.scheme or "")
  if not force and key == applied then
    return
  end
  applied = key
  apply_pre(cfg)
  vim.o.background = mode
  vim.cmd.colorscheme(cfg.scheme)
end

function M.apply_from_file(force)
  local cfg = read_nvim_config()
  M.apply(cfg.family, cfg.mode, force)
end

local polls = {} -- libuv fs_poll handles, created lazily in start()

function M.start()
  if not vim.uv.fs_stat(NVIM_FILE) then
    local bin = vim.fn.expand("~/.local/bin/theme-mode")
    if vim.fn.executable(bin) == 1 then
      vim.fn.system({ bin, "nvim" })
    end
  end

  vim.api.nvim_create_autocmd("ColorScheme", {
    group = vim.api.nvim_create_augroup("ThemeOverrides", { clear = true }),
    callback = apply_overrides,
  })

  M.apply_from_file(true)

  if next(polls) then
    return
  end
  for _, path in ipairs({ NVIM_FILE, MODE_FILE, FAMILY_FILE }) do
    local poll = vim.uv.new_fs_poll()
    if poll then
      poll:start(
        path,
        1000,
        vim.schedule_wrap(function()
          M.apply_from_file(false)
        end)
      )
      polls[#polls + 1] = poll
    end
  end
end

return M
