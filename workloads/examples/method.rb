def calculate(x)
    x + 1
end

i = 0
sum = 0

while i < 3000
    sum = sum + calculate(i)
    i = i + 1
end
