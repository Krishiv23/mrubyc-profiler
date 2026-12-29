i = 0
checksum = 0
while i < 32
  while $phase != 2
    Task.pass
  end
  $alarm = $filtered >= 222 ? 1 : 0
  checksum = checksum + (i + 1) * $alarm
  $phase = 3
  i += 1
  Task.pass
end
$score_result = checksum
