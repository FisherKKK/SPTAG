# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Project Overview

SPTAG (Space Partition Tree And Graph) is a high-performance library for large-scale approximate nearest neighbor (ANN) vector search, developed by Microsoft Research and Bing. It supports billion-scale vector search with online updates and distributed serving.

**Core Algorithms:**
- **SPTAG-KDT**: KD-tree with Relative Neighborhood Graph (RNG) - faster index building
- **SPTAG-BKT**: Balanced K-means Tree with RNG - better accuracy for high-dimensional data
- **SPANN**: Hybrid index combining in-memory head index with SSD-based posting lists for billion-scale datasets

**Key Features:**
- SPFresh: Online vector deletion and insertion (incremental in-place updates)
- SSD-based serving for datasets exceeding memory capacity
- GPU acceleration support
- Distributed serving across multiple machines
- Multiple distance metrics (L2, Cosine)
- Result iterator with relaxed monotonicity support

## Building the Project

### Prerequisites
- CMake >= 3.12.0
- swig >= 4.0.2 (for Python/Java/C# wrappers)
- Boost >= 1.67.0
- GCC >= 5.0 (Linux) or MSVC 14 (Windows)
- OpenMP

### Quick Build
```bash
mkdir build && cd build
cmake -DSPDK=OFF -DROCKSDB=OFF ..
make
```

Build outputs are placed in `Release/` directory at the repository root.

### Build Options
- `-DSPDK=ON`: Enable SPDK for NVMe SSD optimization (requires SPDK setup)
- `-DROCKSDB=ON`: Enable RocksDB for persistent storage
- `-DGPU=ON`: Enable GPU acceleration (requires CUDA)
- `-DURING=ON`: Enable Linux io_uring for async I/O
- `-DLIBRARYONLY=ON`: Build only library, no executables (server, client, tools)
- `-DUSE_ASAN=ON`: Enable AddressSanitizer for memory debugging

### Advanced Features Setup

**SPDK** (for NVMe optimization):
```bash
cd ThirdParty/spdk
./scripts/pkgdep.sh
CC=gcc-9 ./configure
CC=gcc-9 make -j
```

**RocksDB** (for persistent storage):
```bash
mkdir build && cd build
cmake -DUSE_RTTI=1 -DWITH_JEMALLOC=1 -DWITH_SNAPPY=1 -DCMAKE_C_COMPILER=gcc-7 -DCMAKE_CXX_COMPILER=g++-7 -DCMAKE_BUILD_TYPE=Release -DCMAKE_CXX_FLAGS="-fPIC" ..
make -j
sudo make install
```

## Running Tests

### All Tests
```bash
cd Release
./SPTAGTest
```

The test suite uses Boost Test framework. Tests include:
- `AlgoTest.cpp`: Core algorithm testing (BKT, KDT, SPANN)
- `PerfTest.cpp`: Performance benchmarks
- `ConcurrentTest.cpp`: Concurrency and thread-safety tests
- `SPFreshTest.cpp`: Online update/delete functionality
- `SSDServingTest.cpp`: SSD-based index serving
- `KVTest.cpp`: Key-value store tests
- `DistanceTest.cpp`: Distance calculation correctness
- `SIMDTest.cpp`: SIMD optimization validation

### Running Specific Tests
Use Boost Test's runtime filter to run specific test suites or cases:
```bash
./SPTAGTest --run_test=AlgoTest           # Run all algorithm tests
./SPTAGTest --run_test=PerfTest          # Run performance tests
./SPTAGTest --run_test=SPFreshTest       # Run SPFresh tests
```

List all available tests:
```bash
./SPTAGTest --list_content
```

## Key Tools

**Index Builder** - Build search indexes:
```bash
./IndexBuilder -d <dim> -v <Float|Int8|Int16> -i <inputfile> -o <outputdir> -a <BKT|KDT> -t <threads>
```

**Index Searcher** - Search built indexes:
```bash
./IndexSearcher -d <dim> -v <type> -i <queryfile> -x <indexdir> -k <num_results> -t <threads>
```

**Server** - Start search service:
```bash
./server -p <port> -x <indexdir>
```

**Client** - Remote search client:
```bash
./client -a <server_address> -p <port>
```

**SPFresh** - Online index updates:
```bash
./spfresh <config_file>
```

## Architecture

### Core Components (`AnnService/`)

**Index Structure Hierarchy:**
```
VectorIndex (base class)
├── BKT::Index (Balanced K-means Tree)
├── KDT::Index (KD Tree)
└── SPANN::Index (SSD-optimized hybrid index)
```

**Key Modules:**
- `Core/VectorIndex.h`: Base interface for all index types
- `Core/BKT/`: Balanced K-means tree implementation
- `Core/KDT/`: KD-tree implementation
- `Core/SPANN/`: Hybrid index for billion-scale data
- `Core/Common/`: Shared utilities (distance calculation, SIMD, graph structures)
- `Core/MetadataSet.h`: Metadata management for vectors
- `SPFresh/`: Online update/delete implementation

**Helper Utilities:**
- `Helper/VectorSetReader.h`: Multiple file format readers (XVEC, TXT, default)
- `Helper/DiskIO.h`: Disk I/O abstraction (supports SPDK, io_uring)
- `Helper/ThreadPool.h`: Thread pool for parallel operations
- `Helper/AsyncFileReader.h`: Asynchronous file reading

**Server/Client:**
- `Server/`: TCP/UDP search server implementation
- `Client/`: Remote search client
- `Socket/`: Low-level socket communication
- `Aggregator/`: Multi-index aggregation for distributed search

### Index Algorithms

**BKT (Balanced K-means Tree):**
- Uses k-means clustering at each tree node
- Better for high-dimensional data
- More accurate distance bound estimation

**KDT (KD-tree):**
- Traditional KD-tree implementation
- Faster index building
- Lower memory footprint

**SPANN (SSD-optimized Partitioned Ann):**
- In-memory "head" index (BKT/KDT) containing a subset of vectors
- SSD-based "posting" lists storing full vectors
- Suitable for billion-scale datasets exceeding memory capacity

### Distance Metrics
- **L2**: Euclidean distance (default for many applications)
- **Cosine**: Cosine similarity (for normalized vectors)

### Common Patterns

**Index Creation:**
```cpp
auto index = VectorIndex::CreateInstance(IndexAlgoType::BKT, VectorValueType::Float);
index->SetParameter("DistCalcMethod", "L2");
index->SetParameter("NumberOfThreads", "16");
index->BuildIndex(vectorSet, metadataSet);
index->SaveIndex(output_folder);
```

**Parameter Configuration:**
Parameters use a hierarchical section-based system:
- Base parameters: `index->SetParameter("DistCalcMethod", "L2")`
- Section-specific: `index->SetParameter("Ratio", "0.2", "SelectHead")` (for SPANN)

**SIMD Optimizations:**
- AVX/AVX2 instructions used extensively in distance calculations
- Architecture-specific code paths in `Core/Common/SIMDUtils.h`

**Thread Safety:**
- Fine-grained locks via `Helper/FineGrainedLock.h`
- Lock-free data structures in `Helper/LockFree.h`
- Thread pool for parallel operations

## Important Parameters

### Build-time Parameters
- `NumberOfThreads`: Parallelism level for index building
- `NeighborhoodSize`: Graph connectivity (affects index size and quality)
- `TPTNumber`: Number of auxiliary trees for graph construction
- `BKTKMeansK`: Branching factor for BKT trees
- `MaxCheckForRefineGraph`: Graph refinement thoroughness

### Search-time Parameters
- `MaxCheck`: Maximum nodes visited per query (primary latency/quality trade-off)
- `InternalResultNum`: SPANN intermediate result count

## File Formats

**Vector Files:**
- Default: Binary format with dimension header
- XVEC: Standard ANN benchmark format
- TXT: Text-delimited vectors

**Index Files:**
- Stored in directory with configuration and data files
- Contains: trees, graph, vector data, metadata

## Development Notes

**C++17 Standard**: The codebase uses modern C++ features.

**Boost Dependencies**: Heavy use of Boost for:
- Threading (`boost::thread`)
- Serialization (`boost::serialization`)
- Networking (`boost::asio`)
- Filesystem (`boost::filesystem`)

**Error Handling**: Comprehensive error checking via `SPTAG::ErrorCode` enum.

**Configuration**: INI-based configuration via `Helper/SimpleIniReader.h`.

**Platform Support**: Cross-platform (Linux, Windows) with platform-specific code paths in `Core/Common.h`.
