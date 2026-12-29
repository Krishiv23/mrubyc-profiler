# Consume the single-slot mailbox, releasing the producer only after inspection.
i = 0
checksum = 0
while i < 32
  while $phase != 4
    Task.pass
  end
  packet = i % 4 == 3 ? $packet : 0
  checksum = (checksum * 31 + $sample + $filtered * 3 + $alarm * 7 + packet) % 1000003
  $phase = 0
  i += 1
  Task.pass
end
$priority_result = checksum
