# Publish one compact frame per four samples. No real transport is involved.
i = 0
checksum = 0
while i < 32
  while $phase != 3
    Task.pass
  end
  if i % 4 == 3
    $packet = (i + 1) * 1024 + $filtered * 2 + $alarm
    checksum += $packet
  end
  $phase = 4
  i += 1
  Task.pass
end
$yield_result = checksum
