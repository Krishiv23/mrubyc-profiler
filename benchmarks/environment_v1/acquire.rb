# Deterministic simulated sensor, in tenths of a degree.
i = 0
checksum = 0
while i < 32
  while $phase != 0 && $phase != nil
    Task.pass
  end
  $sample = 190 + (i * 17 + 5) % 61
  checksum = checksum + (i + 1) * $sample
  $phase = 1
  i += 1
  Task.pass
end
$arith_result = checksum
