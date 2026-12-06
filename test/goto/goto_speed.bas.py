def main():
    print("""
10 cls
20 i = 0: start_time = timer()
30 print "hello";
""")

    for n in range(40, 1000, 10):
        print(f"{n} goto {n + 10}")

    print("""
1000 i = i + 1: if i < 1000 then goto 30
1010 print "end"
1020 end_time = timer()
1030 print "execution time (ticks):", end_time - start_time
""")


if __name__ == "__main__":
    main()
