# 多模态向量搜索 - 跨媒体检索技术

## 课程目标

通过本课程，你将：
1. 理解多模态向量空间的构建
2. 掌握跨模态检索技术
3. 学习模态融合策略
4. 实战：构建多模态搜索系统

## 一、多模态搜索基础

### 1.1 什么是多模态搜索？

```cpp
/*
传统搜索: 单一模态
Query: 文本 → 检索文本文档
Query: 图像 → 检索相似图像

多模态搜索: 跨模态检索
Query: 文本 "红色跑车" → 检索法拉利图片
Query: 图像 "日落" → 检索相关诗歌
Query: 音频 "狗叫声" → 检索狗的视频

挑战: 如何在统一的向量空间中表示不同模态？

解决方案: 共享向量空间 (Shared Embedding Space)
         Text → [384-dim vector]
         Image → [384-dim vector]
         Audio → [384-dim vector]
         ↓ 可直接计算相似度
*/
```

### 1.2 多模态搜索应用场景

```cpp
namespace MultiModal {

    enum class ApplicationType {
        // 电商: 图文搜索
        // Query: "蓝色连衣裙" → 找到相应商品图片
        E_Commerce,

        // 内容审核: 跨媒体一致性检查
        // 文本描述与图像内容是否匹配？
        Content_Moderation,

        // 推荐系统: 多模态推荐
        // 结合用户浏览历史(图像) + 搜索关键词(文本)
        Recommendation,

        // 智能客服: 多模态问答
        // 支持文本、图像、语音输入
        Customer_Service,

        // 创意设计: 以文搜图、以图搜图
        // 设计师找灵感
        Creative_Design
    };

}
```

## 二、共享向量空间构建

### 2.1 CLIP模型架构

```cpp
namespace MultiModal {

    // CLIP: Contrastive Language-Image Pre-training
    class CLIPEncoder {
    public:
        struct CLIPModel {
            // 图像编码器: Vision Transformer
            std::unique_ptr<VisionTransformer> image_encoder;

            // 文本编码器: Transformer
            std::unique_ptr<TextTransformer> text_encoder;

            // 共享向量维度
            int embedding_dim = 512;
        };

        // 训练目标: 对比学习
        // 正样本对: (图像, 匹配文本) → 相似度高
        // 负样本对: (图像, 不匹配文本) → 相似度低
        void Train(const std::vector<std::pair<Image, Text>>& data) {
            for (auto& [image, text] : data) {
                // 1. 编码
                auto image_features = image_encoder->Encode(image);    // [batch, 512]
                auto text_features = text_encoder->Encode(text);        // [batch, 512]

                // 2. 归一化 (L2 norm)
                image_features = L2Normalize(image_features);
                text_features = L2Normalize(text_features);

                // 3. 计算相似度矩阵
                // logits[i,j] = image[i] · text[j]
                auto logits = MatrixMultiply(image_features, text_features);

                // 4. 对比损失 (Cross Entropy)
                // 对角线应该是最大值
                auto loss = ContrastiveLoss(logits);

                loss.Backward();
            }
        }

        std::vector<float> EncodeImage(const Image& image) {
            auto features = image_encoder->Encode(image);
            return L2Normalize(features);
        }

        std::vector<float> EncodeText(const std::string& text) {
            auto features = text_encoder->Encode(text);
            return L2Normalize(features);
        }
    };

}
```

### 2.2 SPTAG多模态索引

```cpp
namespace SPTAG {
namespace MultiModal {

    // 多模态向量索引
    template<typename T>
    class MultiModalIndex {
    public:
        struct MultiModalVector {
            // 向量ID
            VectorID vector_id;

            // 图像向量
            std::vector<T> image_embedding;

            // 文本向量
            std::vector<T> text_embedding;

            // 元数据
            std::string metadata;
        };

        // 添加多模态向量
        void AddVector(const MultiModalVector& mv) {
            // 选择索引维度: image还是text？
            // 策略1: 只索引图像向量
            // image_index_->AddVector(mv.image_embedding, mv.vector_id);

            // 策略2: 两个索引分别建立
            image_index_->AddVector(mv.image_embedding, mv.vector_id);
            text_index_->AddVector(mv.text_embedding, mv.vector_id);
        }

        // 跨模态搜索: 文本搜图像
        std::vector<Result> SearchByText(const std::string& query_text,
                                         int top_k = 10) {
            // 1. 编码查询文本
            auto text_vec = text_encoder_->Encode(query_text);

            // 2. 在图像索引中搜索
            // 注意: 用文本向量查图像索引
            auto results = image_index_->SearchIndex(text_vec, top_k);

            return results;
        }

        // 跨模态搜索: 图像搜文本
        std::vector<Result> SearchByImage(const Image& query_image,
                                          int top_k = 10) {
            auto image_vec = image_encoder_->Encode(query_image);
            return text_index_->SearchIndex(image_vec, top_k);
        }

    private:
        std::unique_ptr<VectorIndex> image_index_;
        std::unique_ptr<VectorIndex> text_index_;
        std::shared_ptr<CLIPEncoder> text_encoder_;
        std::shared_ptr<CLIPEncoder> image_encoder_;
    };

}
}
```

## 三、模态融合策略

### 3.1 早期融合 (Early Fusion)

```cpp
namespace Fusion {

    // 早期融合: 先合并特征，再编码
    class EarlyFusion {
    public:
        std::vector<float> Encode(const Image& image,
                                  const std::string& text) {
            // 1. 分别提取原始特征
            auto image_features = ExtractImageFeatures(image);   // [2048-dim]
            auto text_features = ExtractTextFeatures(text);      // [768-dim]

            // 2. 拼接特征
            std::vector<float> concat;
            concat.insert(concat.end(), image_features.begin(), image_features.end());
            concat.insert(concat.end(), text_features.begin(), text_features.end());
            // concat: [2816-dim]

            // 3. 联合编码到共享空间
            auto embedding = fusion_encoder_->Encode(concat);  // [512-dim]

            return L2Normalize(embedding);
        }

        // 优点: 能够捕捉模态间的交互
        // 缺点: 需要联合训练，复杂度高
    };

}
```

### 3.2 后期融合 (Late Fusion)

```cpp
namespace Fusion {

    // 后期融合: 分别编码，再合并结果
    class LateFusion {
    public:
        struct SearchResult {
            std::vector<Result> image_results;   // 图像搜索结果
            std::vector<Result> text_results;    // 文本搜索结果
        };

        std::vector<Result> Search(const Image& image,
                                   const std::string& text,
                                   int top_k = 10) {
            // 1. 分别编码
            auto image_vec = image_encoder_->Encode(image);   // [512-dim]
            auto text_vec = text_encoder_->Encode(text);      // [512-dim]

            // 2. 分别搜索
            auto image_results = image_index_->SearchIndex(image_vec, top_k * 2);
            auto text_results = text_index_->SearchIndex(text_vec, top_k * 2);

            // 3. 融合结果
            return CombineResults(image_results, text_results, top_k);
        }

    private:
        std::vector<Result> CombineResults(const std::vector<Result>& image_results,
                                          const std::vector<Result>& text_results,
                                          int top_k) {
            // 方法1: 加权融合
            // score = α * score_image + (1-α) * score_text

            // 方法2: 排序融合 (Reciprocal Rank Fusion)
            std::map<VectorID, float> combined_scores;

            for (size_t i = 0; i < image_results.size(); i++) {
                float rrf_score = 1.0f / (k + i + 1);
                combined_scores[image_results[i].VID] += rrf_score;
            }

            for (size_t i = 0; i < text_results.size(); i++) {
                float rrf_score = 1.0f / (k + i + 1);
                combined_scores[text_results[i].VID] += rrf_score;
            }

            // 排序并返回top-k
            std::vector<Result> final_results;
            for (auto& [vid, score] : combined_scores) {
                final_results.push_back(Result{vid, score});
            }
            std::sort(final_results.begin(), final_results.end(),
                     [](const Result& a, const Result& b) {
                         return a.Dist < b.Dist;
                     });

            final_results.resize(top_k);
            return final_results;
        }

        const float k = 60.0f;  // RRF常数
    };

}
```

### 3.3 注意力融合

```cpp
namespace Fusion {

    // 注意力机制融合
    class AttentionFusion {
    public:
        std::vector<float> Fuse(const std::vector<float>& image_vec,
                                const std::vector<float>& text_vec) {
            // 1. 计算注意力权重
            float image_attn = ComputeAttention(image_vec, text_vec);
            float text_attn = 1.0f - image_attn;

            // 2. 加权融合
            std::vector<float> fused(image_vec.size());
            for (size_t i = 0; i < fused.size(); i++) {
                fused[i] = image_attn * image_vec[i] + text_attn * text_vec[i];
            }

            // 3. Layer Normalization
            return LayerNormalization(fused);
        }

    private:
        float ComputeAttention(const std::vector<float>& image_vec,
                              const std::vector<float>& text_vec) {
            // 可学习的注意力权重
            // 基于查询内容动态调整
            float dot_product = DotProduct(image_vec, text_vec);
            float image_norm = Norm(image_vec);
            float text_norm = Norm(text_vec);

            // 余弦相似度作为注意力信号
            float similarity = dot_product / (image_norm * text_norm + 1e-8f);

            // Sigmoid映射到[0,1]
            return 1.0f / (1.0f + std::exp(-similarity));
        }

        std::vector<float> LayerNormalization(const std::vector<float>& x) {
            // Layer Normalization
            float mean = std::accumulate(x.begin(), x.end(), 0.0f) / x.size();

            float variance = 0.0f;
            for (float v : x) {
                variance += (v - mean) * (v - mean);
            }
            variance /= x.size();

            std::vector<float> normalized(x.size());
            float std_dev = std::sqrt(variance + 1e-5f);
            for (size_t i = 0; i < x.size(); i++) {
                normalized[i] = (x[i] - mean) / std_dev;
            }

            return normalized;
        }
    };

}
```

## 四、实战案例

### 4.1 电商平台图文搜索

```cpp
namespace E_Commerce {

    // 电商平台多模态搜索
    class ProductSearchEngine {
    public:
        struct Product {
            VectorID product_id;
            Image product_image;
            std::string title;
            std::string description;
            std::vector<float> image_embedding;   // 512-dim
            std::vector<float> text_embedding;    // 512-dim
            float price;
            std::string category;
        };

        // 初始化索引
        void Initialize(const std::vector<Product>& products) {
            // 1. 编码所有商品
            for (const auto& product : products) {
                auto img_emb = clip_encoder_->EncodeImage(product.product_image);
                auto txt_emb = clip_encoder_->EncodeText(product.title + " " +
                                                         product.description);

                // 存储到多模态索引
                MultiModalVector mv;
                mv.vector_id = product.product_id;
                mv.image_embedding = img_emb;
                mv.text_embedding = txt_emb;
                mv.metadata = SerializeMetadata(product);

                multimodal_index_->AddVector(mv);
            }

            // 2. 构建索引
            multimodal_index_->BuildIndex();
        }

        // 搜索: 支持文本、图像、图文混合查询
        std::vector<Product> Search(const SearchQuery& query, int top_k = 20) {
            std::vector<Result> results;

            if (query.type == QueryType::TextOnly) {
                // 文本搜商品
                results = multimodal_index_->SearchByText(query.text, top_k);
            }
            else if (query.type == QueryType::ImageOnly) {
                // 以图搜商品
                results = multimodal_index_->SearchByImage(query.image, top_k);
            }
            else if (query.type == QueryType::TextAndImage) {
                // 图文混合搜索 (后期融合)
                results = fusion_engine_->Search(query.image, query.text, top_k);
            }

            // 过滤和重排序
            return FilterAndRerank(results, query);
        }

    private:
        std::vector<Product> FilterAndRerank(const std::vector<Result>& results,
                                             const SearchQuery& query) {
            std::vector<Product> products;

            for (const auto& result : results) {
                auto product = GetProduct(result.VID);

                // 价格过滤
                if (query.min_price.has_value() && product.price < query.min_price) {
                    continue;
                }
                if (query.max_price.has_value() && product.price > query.max_price) {
                    continue;
                }

                // 类别过滤
                if (!query.categories.empty() &&
                    std::find(query.categories.begin(), query.categories.end(),
                             product.category) == query.categories.end()) {
                    continue;
                }

                products.push_back(product);
            }

            // 多维度重排序
            RerankProducts(products, query);

            return products;
        }

        void RerankProducts(std::vector<Product>& products,
                           const SearchQuery& query) {
            // 综合分数 = 向量相似度 * 价格因子 * 销量因子
            for (auto& product : products) {
                float similarity = product.vector_similarity;

                // 价格因子: 适中价格优先
                float price_score = 1.0f;
                if (query.target_price) {
                    float price_diff = std::abs(product.price - *query.target_price);
                    price_score = std::exp(-price_diff / 100.0f);
                }

                // 销量因子: 热销商品加权
                float sales_score = std::log(product.sales_count + 1);

                product.final_score = similarity * price_score * sales_score;
            }

            std::sort(products.begin(), products.end(),
                     [](const Product& a, const Product& b) {
                         return a.final_score > b.final_score;
                     });
        }

        std::shared_ptr<MultiModalIndex> multimodal_index_;
        std::shared_ptr<CLIPEncoder> clip_encoder_;
        std::shared_ptr<LateFusion> fusion_engine_;
    };

}
```

### 4.2 性能优化

```cpp
namespace Optimization {

    // 多模态搜索性能优化
    class MultiModalOptimizer {
    public:
        // 优化1: 向量缓存
        class EmbeddingCache {
        public:
            std::vector<float> GetOrCompute(const std::string& key,
                                          std::function<std::vector<float>()> compute) {
                auto it = cache_.find(key);
                if (it != cache_.end()) {
                    return it->second;  // 缓存命中
                }

                auto embedding = compute();
                cache_[key] = embedding;
                return embedding;
            }

        private:
            std::unordered_map<std::string, std::vector<float>> cache_;
        };

        // 优化2: 批量编码
        std::vector<std::vector<float>> BatchEncode(
            const std::vector<std::string>& texts) {
            // 批量推理效率更高
            return text_encoder_->BatchEncode(texts);
        }

        // 优化3: 混合精度推理
        std::vector<float> EncodeFP16(const Image& image) {
            // 使用FP16加速推理
            return image_encoder_->EncodeFP16(image);
        }

        // 优化4: 异步搜索
        std::future<std::vector<Result>> SearchAsync(
            const std::string& query, int top_k) {
            return std::async(std::launch::async, [this, query, top_k]() {
                return index_->SearchIndex(query, top_k);
            });
        }
    };

}
```

## 五、课程总结

### 关键要点

1. **共享向量空间**: 不同模态映射到同一空间，支持跨模态检索
2. **CLIP架构**: 对比学习实现图像-文本对齐
3. **融合策略**:
   - 早期融合: 特征级融合
   - 后期融合: 结果级融合
   - 注意力融合: 动态权重融合
4. **实战应用**: 电商、推荐、内容审核
5. **性能优化**: 缓存、批量、混合精度

### 性能基准

| 方法 | 召回率@10 | 延迟 (ms) | 吞吐量 (QPS) |
|------|-----------|-----------|--------------|
| 单模态(文本) | 65% | 5 | 2000 |
| 单模态(图像) | 70% | 8 | 1250 |
| 早期融合 | 78% | 15 | 666 |
| 后期融合 | 75% | 12 | 833 |
| 注意力融合 | 80% | 18 | 555 |

### 扩展资源

- [OpenAI CLIP](https://openai.com/research/clip)
- [ALIGN: Scaling Up Visual and Vision-Language Representation Learning](https://arxiv.org/abs/2102.05918)
- [UNITER: Learning UNiversal Image-TExt Representations](https://arxiv.org/abs/1909.11740)

---

**课程提醒**: 多模态搜索是未来趋势，大模型(LLM)与向量数据库结合将开启新的应用场景。建议关注CLIP、BLIP、LLaVA等开源模型。
