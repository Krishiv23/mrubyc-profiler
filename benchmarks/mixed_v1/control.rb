items = 64
i = 0
total = 0
while i < items * 2
  if i < items
    total = total + 1
  else
    total = total + 2
  end
  i = i + 1
end
$branch_result = total
