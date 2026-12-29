# Materialize the next four-element window and sum only populated entries.
window = [0, 0, 0, 0]
i = 0
checksum = 0
while i < 32
  while $phase != 1
    Task.pass
  end
  window = [window[1], window[2], window[3], $sample]
  n = i < 3 ? i + 1 : 4
  $filtered = (window[0] + window[1] + window[2] + window[3]) / n
  checksum = checksum + (i + 1) * $filtered
  $phase = 2
  i += 1
  Task.pass
end
$branch_result = checksum
