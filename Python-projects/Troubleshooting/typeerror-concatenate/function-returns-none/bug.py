def greet(name):
    print("Hello " + name)               # prints the text, but returns nothing

message = "Result: " + greet("Ana")      # greet() returns None: TypeError: can only concatenate str (not "NoneType") to str
