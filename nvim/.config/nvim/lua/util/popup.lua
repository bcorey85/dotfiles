-- Whether this nvim is a throwaway popup: its launcher sets one of these variables.
local M = {}

local FLAGS = {
  "CODEDIFF_POPUP",
  "NEOGIT_POPUP",
  "GIT_QF_POPUP",
  "FYLER_POPUP",
  "ORG_POPUP",
  "INSITU_POPUP",
  "FIND_POPUP",
  "REVIEW_POPUP",
}

function M.active()
  for _, flag in ipairs(FLAGS) do
    if vim.env[flag] ~= nil then
      return true
    end
  end
  return false
end

return M
