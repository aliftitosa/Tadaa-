import AVFoundation

/// Reads the instructions out loud, so the user can follow them from a few steps away or with their back turned.
final class BodyScanSpeaker {

    private let synthesizer = AVSpeechSynthesizer()

    var isSpeaking: Bool { synthesizer.isSpeaking }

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

    /// Does not wait. Whatever was still being said is cut off, so advice is never out of date.
    func start(_ text: String) {
        synthesizer.stopSpeaking(at: .immediate)
        let utterance = AVSpeechUtterance(string: text)
        utterance.voice = AVSpeechSynthesisVoice(language: "id-ID")
        synthesizer.speak(utterance)
    }

    func stop() {
        synthesizer.stopSpeaking(at: .immediate)
        try? AVAudioSession.sharedInstance().setActive(false, options: .notifyOthersOnDeactivation)
    }
}
