# Process 64 batches of 16 deterministic samples. Keep one batch at a time.
def score_sample(sample)
  if sample < 128
    sample * 3 + 7
  else
    255 - sample
  end
end

i = 0
acc = 0
while i < 1024
  batch = []
  j = 0
  while j < 16
    batch << ((i * 17 + 13) % 256)
    i = i + 1
    j = j + 1
  end

  j = 0
  while j < 16
    acc = (acc * 17 + score_sample(batch[j])) % 65521
    j = j + 1
  end
end
$single_checksum = acc
