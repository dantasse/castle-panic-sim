CXX ?= g++
FLAGS = -O3 -march=native -std=c++20 -pthread
all: libcp.so rules bound
libcp.so: lib.cpp core.h
	$(CXX) $(FLAGS) -ffast-math -shared -fPIC lib.cpp -o $@
rules: rules.cpp core.h
	$(CXX) $(FLAGS) rules.cpp -o $@
bound: bound.cpp core.h
	$(CXX) $(FLAGS) -ffast-math -fno-finite-math-only bound.cpp -o $@
