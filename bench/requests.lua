-- Every request asks for another post and has another request ID, so no server can answer from the last one.
local n = 0
request = function()
  n = n + 1
  wrk.headers["X-Request-Id"] = string.format("%08x", n)
  return wrk.format("GET", "/posts/" .. n % 100000)
end
