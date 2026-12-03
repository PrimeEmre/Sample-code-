row = "apple,1.20,3".split(",")     # every piece of a split string is text
price = row[1]
print(price + 0.50)                     # TypeError: can only concatenate str (not "float") to str
