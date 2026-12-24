items = 64
def score(a)
  a[0] + a[1] + a[2] + a[3]
end
i = 0
total = 0
while i < items
  a = [i, i + 1, i + 2, i + 3]
  total = total + score(a)
  i = i + 1
end
$score_result = total
