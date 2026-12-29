# Reuse four slots and replace the oldest sample in the running sum.
window = [0, 0, 0, 0]
i = 0
sum = 0
checksum = 0
while i < 32
  while $phase != 1
    Task.pass
  end
  slot = i % 4
  sum = sum + $sample - window[slot]
  window[slot] = $sample
  n = i < 3 ? i + 1 : 4
  $filtered = sum / n
  checksum = checksum + (i + 1) * $filtered
  $phase = 2
  i += 1
  Task.pass
end
$branch_result = checksum
