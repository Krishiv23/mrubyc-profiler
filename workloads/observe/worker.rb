# Short-lived arrays share the allocator with the arithmetic task.
i = 0
sum = 0
while i < 1000
  pair = [i, i + 1]
  sum += pair[1]
  i += 1
  Task.pass if i % 250 == 0
end
sleep_ms(2)
raise "array" unless sum == 500500
