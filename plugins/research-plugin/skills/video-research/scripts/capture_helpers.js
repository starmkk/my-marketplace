// 유튜브 영상 페이지에서 실행하는 캡처 도우미. 화면에 띄운 뒤 스크린샷으로 저장한다.
(() => {
  const video = document.querySelector("video");
  if (!video) {
    throw new Error("영상 요소를 찾지 못했습니다");
  }
  document.getElementById("movie_player")?.setPlaybackQualityRange?.("hd1080", "hd1080");

  const isAdShowing = () =>
    document.getElementById("movie_player")?.classList.contains("ad-showing") ?? false;

  // 창이 그림보다 작으면 스크린샷의 가장자리가 조용히 잘리므로 오류로 알린다.
  const requireWindow = (width, height) => {
    if (window.innerWidth < width || window.innerHeight < height) {
      throw new Error(`창이 작습니다: ${window.innerWidth}×${window.innerHeight}, 필요 ${width}×${height}`);
    }
  };

  const display = (element) => {
    let overlay = document.getElementById("video-research-overlay");
    if (!overlay) {
      overlay = document.createElement("div");
      overlay.id = "video-research-overlay";
      overlay.style = "position:fixed;inset:0;z-index:99999;background:#000";
      document.body.appendChild(overlay);
    }
    overlay.replaceChildren(element);
  };

  // 실패했을 때 직전 장면이 남아 잘못 저장되지 않도록 먼저 비운다.
  const clearDisplay = () => display(document.createElement("div"));

  const grab = async (seconds) => {
    if (isAdShowing()) {
      throw new Error("광고가 재생 중입니다. 끝난 뒤 다시 실행하세요");
    }
    if (!(seconds >= 0 && seconds <= video.duration)) {
      throw new Error(`영상 길이를 벗어난 시각입니다: ${seconds}`);
    }
    video.pause(); // 광고 중에 멈추면 광고가 끝나지 않으므로 광고 확인 뒤에 멈춘다.
    await new Promise((resolve, reject) => {
      const timer = setTimeout(() => reject(new Error(`이동 시간 초과: ${seconds}초`)), 10000);
      video.addEventListener("seeked", () => {
        clearTimeout(timer);
        resolve();
      }, { once: true });
      video.currentTime = seconds;
    });
    // seeked 직후에는 이전 화면이 남아 있을 수 있어 잠시 기다린다.
    await new Promise((resolve) => setTimeout(resolve, 250));
    const canvas = document.createElement("canvas");
    canvas.width = video.videoWidth;
    canvas.height = video.videoHeight;
    canvas.getContext("2d").drawImage(video, 0, 0);
    return canvas;
  };

  // 여러 시각의 장면을 표처럼 모아 보여 준다.
  window.showSheet = async (times, columns = 4) => {
    clearDisplay();
    const width = 1280 / columns;
    const height = (width * 9) / 16;
    const sheet = document.createElement("canvas");
    sheet.width = 1280;
    sheet.height = Math.ceil(times.length / columns) * height;
    requireWindow(sheet.width, sheet.height);
    const context = sheet.getContext("2d");
    for (const [index, seconds] of times.entries()) {
      const x = (index % columns) * width;
      const y = Math.floor(index / columns) * height;
      context.drawImage(await grab(seconds), x, y, width, height);
      context.fillStyle = "#000";
      context.fillRect(x, y, 70, 20);
      context.fillStyle = "#ff0";
      context.font = "15px sans-serif";
      context.fillText(`${seconds}s`, x + 4, y + 15);
    }
    display(sheet);
    return { frames: times.length, source: [video.videoWidth, video.videoHeight] };
  };

  // 한 장면을 1280×720 창에 꽉 차게 보여 준다.
  window.showCut = async (seconds) => {
    clearDisplay();
    requireWindow(1280, 720);
    const canvas = await grab(seconds);
    canvas.style = "width:1280px;height:720px;display:block;object-fit:contain";
    if (Math.abs(video.currentTime - seconds) > 0.5) {
      throw new Error(`요청한 시각과 다릅니다: 요청 ${seconds}, 실제 ${video.currentTime}`);
    }
    display(canvas);
    await new Promise((resolve) => setTimeout(resolve, 200));
    return { requested: seconds, actual: video.currentTime };
  };

  return { ready: true, adShowing: isAdShowing(), duration: video.duration };
})();
