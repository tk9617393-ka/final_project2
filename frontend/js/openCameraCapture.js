export function openCameraCapture(onCaptured, onError) {
  const cameraPreview = document.getElementById("camera-preview");
  const video = document.getElementById("camera-video");
  const canvas = document.getElementById("camera-canvas");
  const takeButton = document.getElementById("take-photo-button");
  const closeButton = document.getElementById("close-camera-button");
  const status = document.getElementById("camera-status");
  let stream = null;
  let stopped = false;

  const stopCamera = () => {
    stopped = true;
    if (stream) {
      stream.getTracks().forEach((track) => track.stop());
      stream = null;
    }
    video.srcObject = null;
    cameraPreview.hidden = true;
    status.textContent = "";
  };

  const closeHandler = () => stopCamera();
  closeButton.addEventListener("click", closeHandler, { once: true });

  cameraPreview.hidden = false;
  status.textContent = "正在開啟鏡頭...";

  if (!navigator.mediaDevices || !navigator.mediaDevices.getUserMedia) {
    status.textContent = "此瀏覽器不支援鏡頭；請使用「選擇照片／相簿」。";
    onError("此瀏覽器不支援鏡頭；請使用「選擇照片／相簿」");
    return stopCamera;
  }

  navigator.mediaDevices.getUserMedia({
    video: { facingMode: "environment" },
    audio: false,
  }).then((mediaStream) => {
    if (stopped) {
      mediaStream.getTracks().forEach((track) => track.stop());
      return;
    }
    stream = mediaStream;
    video.srcObject = stream;
    status.textContent = "";

    takeButton.onclick = () => {
      if (!video.videoWidth || !video.videoHeight) {
        status.textContent = "鏡頭尚未就緒，請稍候再拍";
        return;
      }
      canvas.width = video.videoWidth;
      canvas.height = video.videoHeight;
      canvas.getContext("2d").drawImage(video, 0, 0, canvas.width, canvas.height);
      canvas.toBlob((blob) => {
        if (!blob) {
          status.textContent = "拍照失敗，請重試";
          onError("拍照失敗，請重試");
          return;
        }
        const file = new File([blob], `現場拍照-${Date.now()}.jpg`, { type: "image/jpeg" });
        onCaptured(file);
        stopCamera();
      }, "image/jpeg", 0.92);
    };
  }).catch((error) => {
    const denied = error && ["NotAllowedError", "PermissionDeniedError"].includes(error.name);
    const message = denied
      ? "相機權限遭拒絕，請允許瀏覽器使用鏡頭後再試"
      : "無法開啟鏡頭，請確認電腦已連接鏡頭或使用相簿選圖";
    status.textContent = message;
    onError(message);
  });

  return stopCamera;
}
