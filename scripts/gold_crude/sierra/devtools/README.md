# Syntax-checking ACSIL studies on Linux (no Windows compiler here)
`winshim/` is a minimal stand-in for `windows.h` / `io.h` so g++ can parse Sierra's own headers. It catches C++ errors (e.g. the `min`/`max` macro clash in
`scstructures.h`), NOT link or runtime errors; the real build is Sierra's (Analysis >> Build Custom Studies DLL).

    cd /mnt/c/SierraChart-DTC/ACS_Source && g++ -std=c++17 -fsyntax-only -Wall -Wextra -fpermissive \
      -I/home/mmoniz/trading-journal/scripts/gold_crude/sierra/devtools/winshim -I. <study.cpp>
