import AVFoundation

/// Reads the instructions out loud: during a scan the screen faces away from the user.
final class BodyScanSpeaker {

    private let synthesizer = AVSpeechSynthesizer()

    func prepare() {
        try? AVAudioSession.sharedInstance().setCategory(.playback, options: .duckOthers)
        try? AVAudioSession.sharedInstance().setActive(true)
    }

    /// Returns when the sentence is finished.
    func say(_ text: String) async throws {
        start(text)
        repeat {
            try await Task.sleep(for: .milliseconds(150))
        } while synthesizer.isSpeaking
    }

    /// Does not wait, so a countdown keeps its rhythm.
    func start(_ text: String) {
        let utterance = AVSpeechUtterance(string: text)
        utterance.voice = AVSpeechSynthesisVoice(language: "id-ID")
        synthesizer.speak(utterance)
    }

    func stop() {
        synthesizer.stopSpeaking(at: .immediate)
        try? AVAudioSession.sharedInstance().setActive(false, options: .notifyOthersOnDeactivation)
    }
}
