# 画面检查模型

出图进入包装前，用本目录模型检查画面是否正立。检查只判断，不旋转横图去凑画幅。

- `face_detection_yunet_2023mar.onnx`：OpenCV Zoo YuNet 人脸检测，Apache-2.0。来源：https://github.com/opencv/opencv_zoo
- `image_orientation_small.onnx`：tinylens/image-orientation-small 的 fp32 ONNX，Apache-2.0。来源：https://huggingface.co/tinylens/image-orientation-small
