print("School Marks Analyzer")
sn=input("Student name:")
mm=float(input("Math marks:"))
sm=float(input("Science marks:"))
em=float(input("English marks:"))
print("-------------------------------")
tm=mm+sm+em
avg=tm/3
print("Student name:",sn)
print("Total marks :",tm)
print("Average marks:",avg)