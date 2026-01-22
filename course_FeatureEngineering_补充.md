# 向量特征工程 - 从数据到向量

## 课程目标

通过本课程，你将：
1. 理解特征工程的重要性
2. 掌握降维技术
3. 学习特征选择方法
4. 实战：构建高质量向量表示

## 一、特征工程基础

### 1.1 为什么需要特征工程？

```cpp
/*
原始数据 → 特征提取 → 向量化 → 搜索

问题: 原始数据往往不适合直接搜索

示例1: 文本搜索
原始数据: "这是一个很好的向量搜索教程"
直接方法: Bag of Words (10,000维稀疏向量)
问题: 维度灾难、语义缺失

示例2: 图像搜索
原始数据: 224x224x3 = 150,528维像素
问题: 维度太高、计算慢、噪声多

解决方案: 特征工程
- 降维: 150,528维 → 128维
- 提取语义信息
- 去除噪声
*/
```

## 二、降维技术

### 2.1 PCA (主成分分析)

```cpp
namespace DimensionalityReduction {

    // PCA降维
    class PCA {
    public:
        struct PCAModel {
            std::vector<std::vector<float>> components;  // 主成分
            std::vector<float> mean;                     // 均值
            std::vector<float> explained_variance;       // 解释方差比
        };

        PCAModel Train(const std::vector<std::vector<float>>& vectors,
                     int target_dim = 128) {
            PCAModel model;

            int num_samples = vectors.size();
            int original_dim = vectors[0].size();

            // 1. 中心化数据
            model.mean = ComputeMean(vectors);

            std::vector<std::vector<float>> centered(num_samples);
            for (int i = 0; i < num_samples; i++) {
                centered[i].resize(original_dim);
                for (int d = 0; d < original_dim; d++) {
                    centered[i][d] = vectors[i][d] - model.mean[d];
                }
            }

            // 2. 计算协方差矩阵
            std::vector<std::vector<float>> cov(original_dim,
                                                    std::vector<float>(original_dim, 0.0f));

            for (int i = 0; i < num_samples; i++) {
                for (int d1 = 0; d1 < original_dim; d1++) {
                    for (int d2 = 0; d2 < original_dim; d2++) {
                        cov[d1][d2] += centered[i][d1] * centered[i][d2];
                    }
                }
            }

            // 3. 特征值分解
            auto eigenvalues = EigenDecomposition(cov);

            // 4. 选择top-k个主成分
            model.components = eigenvalues.vectors;

            return model;
        }
    };

}
```

## 三、实战案例

### 3.1 文本向量化对比

```cpp
namespace TextEmbedding {

    // 对比不同文本向量化方法
    class TextEmbeddingComparison {
    public:
        void CompareMethods(const std::vector<std::string>& documents) {

            // 方法1: TF-IDF + LSA
            // 方法2: Word2Vec
            // 方法3: BERT
            // 方法4: Sentence-BERT

            // 评估搜索质量
        }
    };

}
```

## 四、总结

### 关键要点

1. **特征工程**提升数据质量
2. **降维**降低计算复杂度
3. **特征选择**去除冗余
4. **归一化**确保可比性
5. **多模态**融合丰富信息

### 扩展资源

- [scikit-learn Feature Selection](https://scikit-learn.org/stable/modules/feature_selection.html)
- [BERT Embeddings](https://github.com/google-research/bert)

---

**课程提醒**: "Garbage in, garbage out" - 特征工程是数据科学中最重要但最容易被忽视的环节。好的特征可以让简单的算法超越复杂的模型。
