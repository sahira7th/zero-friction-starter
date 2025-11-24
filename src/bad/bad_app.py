import json, os, sys
from math import *
import time as t

DEBUG=True
def greet(name, items=[]):
    x=1; y=2
    print("hello,"+name)
    try: 1/0
    except: pass
    if items==[]: items.append("first")
    return items
