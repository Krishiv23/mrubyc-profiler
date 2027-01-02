# Sum the first 4000 odd numbers.
def odd_value(i)
  i * 2 + 1
end

def accumulate(total, i)
  total + odd_value(i)
end

i = 0
total = 0
while i < 4000
  total = accumulate(total, i)
  i += 1
  Task.pass if i % 500 == 0
end
raise "sum" unless total == 16000000
