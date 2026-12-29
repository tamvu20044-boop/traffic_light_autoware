#include <NvInfer.h>
#include <NvInferPlugin.h>

#include <fstream>
#include <iostream>
#include <iterator>
#include <memory>
#include <vector>

class Logger : public nvinfer1::ILogger
{
public:
    void log(Severity severity,
             const char* msg) noexcept override
    {
        if (severity <= Severity::kWARNING)
            std::cerr << "[TRT] " << msg << '\n';
    }
};

int main(int argc, char** argv)
{
    if (argc != 2) {
        std::cerr << "Usage: inspect_engine model.engine\n";
        return 1;
    }

    Logger logger;

    if (!initLibNvInferPlugins(&logger, "")) {
        std::cerr << "Plugin initialization failed\n";
        return 1;
    }

    std::ifstream file(argv[1], std::ios::binary);

    if (!file) {
        std::cerr << "Cannot open engine\n";
        return 1;
    }

    std::vector<char> data(
        (std::istreambuf_iterator<char>(file)),
        std::istreambuf_iterator<char>()
    );

    std::unique_ptr<nvinfer1::IRuntime> runtime(
        nvinfer1::createInferRuntime(logger)
    );

    if (!runtime) {
        std::cerr << "Cannot create runtime\n";
        return 1;
    }

    std::unique_ptr<nvinfer1::ICudaEngine> engine(
        runtime->deserializeCudaEngine(
            data.data(), data.size()
        )
    );

    if (!engine) {
        std::cerr << "Cannot deserialize engine\n";
        return 1;
    }

    int count = engine->getNbIOTensors();

    std::cout << "\n===== ENGINE INFO =====\n";
    std::cout << "IO Tensor count: " << count << "\n";

    for (int i = 0; i < count; ++i) {

        const char* name = engine->getIOTensorName(i);

        auto shape = engine->getTensorShape(name);
        auto mode = engine->getTensorIOMode(name);

        std::cout << "\nTensor " << i << "\n";
        std::cout << "Name: " << name << "\n";

        std::cout << "Mode: "
                  << (mode == nvinfer1::TensorIOMode::kINPUT
                      ? "INPUT" : "OUTPUT")
                  << "\n";

        std::cout << "Shape: [";

        for (int j = 0; j < shape.nbDims; ++j) {
            std::cout << shape.d[j];

            if (j + 1 < shape.nbDims)
                std::cout << ", ";
        }

        std::cout << "]\n";
    }

    std::cout << "\n===== AUTOWARE BRANCH =====\n";

    if (count == 2) {
        std::cout << "Plain YOLOX\n";
        std::cout << "needs_output_decode_ = true\n";
        std::cout << "multiScaleFeedforwardAndDecode()\n";
    }
    else if (count == 5) {
        std::cout << "EfficientNMS branch\n";
        std::cout << "needs_output_decode_ = false\n";
        std::cout << "multiScaleFeedforward()\n";
    }
    else {
        std::cout << "Default decode branch\n";
    }

    return 0;
}
