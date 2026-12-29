import AVFoundation
import Foundation

/// Reads the instructions out loud, so the user can follow them from a few steps away or with their back turned.
/// Plays our own recording of a sentence when there is one (`Resources/Voice`, see `docs/naskah_suara.md`);
/// anything without a recording is read by the best Indonesian voice on this iPhone.
final class BodyScanSpeaker {

    private let synthesizer = AVSpeechSynthesizer()
    private var player: AVAudioPlayer?

    private lazy var voice = AVSpeechSynthesisVoice.speechVoices()
        .filter { $0.language == "id-ID" }
        .max { $0.quality.rawValue < $1.quality.rawValue } ?? AVSpeechSynthesisVoice(language: "id-ID")

    var isSpeaking: Bool { synthesizer.isSpeaking || player?.isPlaying == true }

    func prepare() {
        try? AVAudioSession.sharedInstance().setCategory(.playback, options: .duckOthers)
        try? AVAudioSession.sharedInstance().setActive(true)
    }

    /// Returns when the sentence is finished.
    func say(_ text: String) async throws {
        start(text)
        repeat {
            try await Task.sleep(for: .milliseconds(150))
        } while isSpeaking
    }

    /// Does not wait. Whatever was still being said is cut off, so advice is never out of date.
    func start(_ text: String) {
        silence()
        if let url = Self.recording(of: text), let recording = try? AVAudioPlayer(contentsOf: url), recording.play() {
            player = recording
            return
        }
        let utterance = AVSpeechUtterance(string: text)
        utterance.voice = voice
        synthesizer.speak(utterance)
    }

    func stop() {
        silence()
        try? AVAudioSession.sharedInstance().setActive(false, options: .notifyOthersOnDeactivation)
    }

    private func silence() {
        player?.stop()
        player = nil
        synthesizer.stopSpeaking(at: .immediate)
    }

    /// "Tengok kiri pelan-pelan" is recorded as `suara_tengok_kiri_pelan_pelan.m4a`.
    private static func recording(of text: String) -> URL? {
        let words = text.lowercased().split { !$0.isLetter && !$0.isNumber }
        let name = "suara_" + words.joined(separator: "_")
        return ["m4a", "mp3", "wav"].lazy.compactMap { Bundle.main.url(forResource: name, withExtension: $0) }.first
    }
}
