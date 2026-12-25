import AVFoundation

enum Sound: String, CaseIterable {
    case chop, mine, pickup, coin, squish, poof, hurt, swing, unlock, eat, open, close, deny, heal
    case shatter = "break"
}

/// Small pools of preloaded players so quick repeated effects never cut each other off,
/// and one looping track per biome that crossfades slowly as the hero walks between biomes.
final class SoundBank {
    static let shared = SoundBank()
    private static let musicVolume: Float = 0.32

    private var pools: [Sound: [AVAudioPlayer]] = [:]
    private var cursors: [Sound: Int] = [:]
    private var lastPlayed: [Sound: TimeInterval] = [:]
    private var tracks: [Biome: AVAudioPlayer] = [:]
    private var currentBiome: Biome?

    var effectsMuted: Bool {
        didSet { UserDefaults.standard.set(effectsMuted, forKey: "effectsMuted") }
    }

    var musicMuted: Bool {
        didSet {
            UserDefaults.standard.set(musicMuted, forKey: "musicMuted")
            if let biome = currentBiome { fade(to: biome, duration: 0.6) }
        }
    }

    private init() {
        effectsMuted = UserDefaults.standard.bool(forKey: "effectsMuted")
        musicMuted = UserDefaults.standard.bool(forKey: "musicMuted")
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
        guard !effectsMuted, let pool = pools[sound], !pool.isEmpty else { return }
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

    /// Fades the music over to the biome's track; the old one fades out at the same time.
    func playMusic(for biome: Biome, fade duration: TimeInterval = 4) {
        guard biome != currentBiome else { return }
        currentBiome = biome
        fade(to: biome, duration: duration)
    }

    private func fade(to biome: Biome, duration: TimeInterval) {
        if tracks[biome] == nil, let url = Bundle.main.url(forResource: biome.musicName, withExtension: "wav"),
           let player = try? AVAudioPlayer(contentsOf: url) {
            player.numberOfLoops = -1
            player.volume = 0
            tracks[biome] = player
        }
        for (kind, player) in tracks {
            let target: Float = kind == biome && !musicMuted ? SoundBank.musicVolume : 0
            if target > 0, !player.isPlaying { player.play() }
            player.setVolume(target, fadeDuration: duration)
            if target == 0 {
                // Pause tracks once they are silent, so only one keeps playing.
                DispatchQueue.main.asyncAfter(deadline: .now() + duration + 0.1) { [weak self] in
                    guard let self = self, self.currentBiome != kind || self.musicMuted else { return }
                    player.pause()
                }
            }
        }
    }
}
