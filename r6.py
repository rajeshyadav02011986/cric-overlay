print("Welcome to the discount calculator!")
op=float(input("Enter the price of the item:"))
dp=float(input("Enter the discount percentage:"))
da=(dp/100)*op
fp=op-da
print("Original price:",op)
print("Discount amount:",da)
print("Final price after discount:",fp)


