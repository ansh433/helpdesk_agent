// Record one spoken question with the microphone.

// Chrome, Firefox and newer Safari record WebM. Older Safari only records MP4.
const RECORDING_TYPES = ["audio/webm;codecs=opus", "audio/mp4"];

// Browsers only offer the microphone on localhost or over HTTPS.
export function canRecord() {
  return Boolean(navigator.mediaDevices?.getUserMedia && window.MediaRecorder);
}

/** Starts recording. `finished` resolves to the recording, after `stop` or `maxSeconds`. */
export async function startRecording(maxSeconds) {
  const microphone = await openMicrophone();
  const recorder = new MediaRecorder(microphone, {
    mimeType: RECORDING_TYPES.find((type) => MediaRecorder.isTypeSupported(type)),
  });
  const chunks = [];
  const timeLimit = setTimeout(() => recorder.stop(), maxSeconds * 1000);

  const finished = new Promise((resolve) => {
    recorder.ondataavailable = (event) => chunks.push(event.data);
    recorder.onstop = () => {
      clearTimeout(timeLimit);
      // Turns off the browser's "microphone in use" sign.
      microphone.getTracks().forEach((track) => track.stop());
      resolve(new Blob(chunks, { type: recorder.mimeType }));
    };
  });

  recorder.start();
  return { stop: () => recorder.state === "recording" && recorder.stop(), finished };
}

async function openMicrophone() {
  try {
    return await navigator.mediaDevices.getUserMedia({ audio: true });
  } catch (error) {
    if (error.name === "NotAllowedError") {
      throw new Error("Allow the microphone in your browser to speak, or type your question.");
    }
    throw new Error("No microphone was found. You can type your question instead.");
  }
}
