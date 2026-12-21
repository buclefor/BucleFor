import AVFoundation

enum Sound: String, CaseIterable {
    case chop, mine, pickup, coin, squish, poof, hurt, swing, unlock, eat, open, close, deny, heal
    case shatter = "break"
}

/// Small pools of preloaded players so quick repeated effects never cut each other off.
final class SoundBank {
    static let shared = SoundBank()

    private var pools: [Sound: [AVAudioPlayer]] = [:]
    private var cursors: [Sound: Int] = [:]
    private var lastPlayed: [Sound: TimeInterval] = [:]
    private var music: AVAudioPlayer?

    private init() {
        try? AVAudioSession.sharedInstance().setCategory(.ambient, mode: .default)
        try? AVAudioSession.sharedInstance().setActive(true)
        for sound in Sound.allCases {
            guard let url = Bundle.main.url(forResource: "sfx_" + sound.rawValue, withExtension: "wav") else { continue }
            pools[sound] = (0..<3).compactMap { _ -> AVAudioPlayer? in
                guard let player = try? AVAudioPlayer(contentsOf: url) else { return nil }
                player.enableRate = true
                player.prepareToPlay()
                return player
            }
        }
    }

    func play(_ sound: Sound, volume: Float = 1, pitchJitter: Float = 0.08) {
        guard let pool = pools[sound], !pool.isEmpty else { return }
        let now = Date().timeIntervalSince1970
        if let last = lastPlayed[sound], now - last < 0.035 { return }
        lastPlayed[sound] = now
        let index = (cursors[sound] ?? 0) % pool.count
        cursors[sound] = index + 1
        let player = pool[index]
        player.currentTime = 0
        player.volume = volume
        player.rate = 1 + Float.random(in: -pitchJitter...pitchJitter)
        player.play()
    }

    func startMusic() {
        guard music == nil, let url = Bundle.main.url(forResource: "music", withExtension: "wav") else { return }
        music = try? AVAudioPlayer(contentsOf: url)
        music?.numberOfLoops = -1
        music?.volume = 0.32
        music?.play()
    }
}
