-- Synchronous herdr calls, made through herdr-api so tuios works too.
local M = {}

-- Trimmed stdout, or nil on failure or empty output.
local function output(args)
  local cmd = { "herdr-api" }
  vim.list_extend(cmd, args)
  local res = vim.system(cmd, { text = true }):wait()
  if res.code ~= 0 or not res.stdout or res.stdout == "" then
    return nil
  end
  return vim.trim(res.stdout)
end

-- The decoded `result` object of a JSON reply, or nil.
function M.result(args)
  local out = output(args)
  if not out then
    return nil
  end
  local ok, data = pcall(vim.json.decode, out)
  if not ok or not data or not data.result then
    return nil
  end
  return data.result
end

return M
