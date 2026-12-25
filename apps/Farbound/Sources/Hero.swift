import CoreGraphics
import UIKit

/// A colour the character creator can change on the hero (tools/build_hero4.py marks which pixels
/// follow which one, in the red channel of the mask sheets).
enum LookSlot: Int, CaseIterable, Identifiable {
    case hair = 1, skin, tunic, cape, pants

    var id: Int { rawValue }

    var title: String {
        switch self {
        case .hair: return "Hair"
        case .skin: return "Skin"
        case .tunic: return "Tunic"
        case .cape: return "Cape"
        case .pants: return "Pants"
        }
    }

    /// The first colour of each list is the one the sprites are drawn in.
    var palette: [Appearance.RGB] {
        switch self {
        case .hair: return [(98, 52, 41), (153, 62, 32), (80, 52, 40), (40, 34, 40), (214, 168, 80), (180, 50, 30), (200, 200, 210),
                            (60, 90, 170), (200, 90, 140), (70, 140, 80)]
        case .skin: return [(228, 171, 142), (244, 182, 99), (250, 205, 160), (215, 152, 102), (182, 120, 80), (134, 86, 58), (96, 62, 46)]
        case .tunic: return [(73, 72, 78), (32, 102, 102), (32, 62, 130), (40, 110, 50), (80, 45, 120), (130, 40, 40), (70, 74, 84),
                             (100, 66, 40), (150, 120, 40)]
        case .cape: return [(156, 50, 51), (32, 60, 140), (30, 100, 50), (90, 30, 120), (40, 36, 44), (160, 120, 30),
                            (190, 190, 200), (30, 110, 110)]
        case .pants: return [(73, 72, 78), (40, 62, 82), (80, 56, 40), (34, 34, 40), (40, 72, 44), (80, 80, 90), (150, 140, 110), (100, 36, 36)]
        }
    }
}

/// How the player's adventurer looks: chosen in the character creator and kept in the save.
struct Appearance: Codable, Equatable {
    var name = "Wren"
    // Colour choices (older saves used the same names for the paper-doll wardrobe; they still load).
    var skin = 0
    var hair = 0
    var tunic = 0
    var capeColor = 0
    var pants = 0

    typealias RGB = (CGFloat, CGFloat, CGFloat)

    init() {}

    enum CodingKeys: String, CodingKey {
        case name, skin, hair, tunic, capeColor, pants
    }

    init(from decoder: Decoder) throws {
        let values = try decoder.container(keyedBy: CodingKeys.self)
        name = try values.decodeIfPresent(String.self, forKey: .name) ?? "Wren"
        skin = try values.decodeIfPresent(Int.self, forKey: .skin) ?? 0
        hair = try values.decodeIfPresent(Int.self, forKey: .hair) ?? 0
        tunic = try values.decodeIfPresent(Int.self, forKey: .tunic) ?? 0
        capeColor = try values.decodeIfPresent(Int.self, forKey: .capeColor) ?? 0
        pants = try values.decodeIfPresent(Int.self, forKey: .pants) ?? 0
    }

    private static func wrap(_ value: Int, _ count: Int) -> Int {
        guard count > 0 else { return 0 }
        return ((value % count) + count) % count
    }

    func colorIndex(of slot: LookSlot) -> Int {
        let value: Int
        switch slot {
        case .hair: value = hair
        case .skin: value = skin
        case .tunic: value = tunic
        case .cape: value = capeColor
        case .pants: value = pants
        }
        return Appearance.wrap(value, slot.palette.count)
    }

    mutating func setColor(_ value: Int, of slot: LookSlot) {
        let v = Appearance.wrap(value, slot.palette.count)
        switch slot {
        case .hair: hair = v
        case .skin: skin = v
        case .tunic: tunic = v
        case .cape: capeColor = v
        case .pants: pants = v
        }
    }

    func color(of slot: LookSlot) -> RGB { slot.palette[colorIndex(of: slot)] }

    static func random() -> Appearance {
        var look = Appearance()
        for slot in LookSlot.allCases { look.setColor(Int.random(in: 0..<slot.palette.count), of: slot) }
        look.name = ["Wren", "Finn", "Rowan", "Ash", "Kael", "Ivy", "Nora", "Lyra", "Mira", "Tess"].randomElement()!
        return look
    }
}

/// The hero drawn from Rafa's sprite sheet (tools/build_hero4.py), recoloured with the player's choices:
/// every pixel that follows a creator colour is multiplied by how far that colour is from the one it was
/// drawn in, so the shading of the original stays.
enum HeroArt {
    /// Frame size in pixels (and points).
    static let frameWidth = 64
    static let frameHeight = 64
    /// Pixels from the bottom of a frame to the soles of the feet.
    static let footRow = 4
    static let idleFrames = 4
    static let walkFrames = 8
    static let walkColumns = idleFrames + walkFrames
    static let attackFrames = 8

    /// Sheet kinds: "walk" (8 rows x 12 frames) and "attack" (8 rows x 72 frames).
    static func sheet(_ kind: String, for look: Appearance) -> CGImage? {
        guard let base = image("hero_\(kind)"), let maskImage = image("hero_\(kind)_mask") else { return nil }
        let width = base.width
        let height = base.height
        var out = pixels(of: base, width: width, height: height)
        let mask = pixels(of: maskImage, width: width, height: height)
        var factors: [Int: (CGFloat, CGFloat, CGFloat)] = [:]
        for slot in LookSlot.allCases {
            let from = slot.palette[0]
            let to = look.color(of: slot)
            factors[slot.rawValue] = (to.0 / from.0, to.1 / from.1, to.2 / from.2)
        }
        for p in 0..<(width * height) {
            let i = p * 4
            guard out[i + 3] > 0, let f = factors[Int(mask[i])], f != (1, 1, 1) else { continue }
            out[i] = UInt8(min(255, CGFloat(out[i]) * f.0))
            out[i + 1] = UInt8(min(255, CGFloat(out[i + 1]) * f.1))
            out[i + 2] = UInt8(min(255, CGFloat(out[i + 2]) * f.2))
        }
        let data = Data(out) as CFData
        guard let provider = CGDataProvider(data: data) else { return nil }
        return CGImage(width: width, height: height, bitsPerComponent: 8, bitsPerPixel: 32, bytesPerRow: width * 4,
                       space: CGColorSpaceCreateDeviceRGB(),
                       bitmapInfo: CGBitmapInfo(rawValue: CGImageAlphaInfo.premultipliedLast.rawValue),
                       provider: provider, decode: nil, shouldInterpolate: false, intent: .defaultIntent)
    }

    private static func image(_ name: String) -> CGImage? { UIImage(named: name)?.cgImage }

    /// One frame of the walk sheet, for the creator's preview.
    static func preview(_ look: Appearance, direction: Int, column: Int = 0) -> UIImage? {
        guard let sheet = sheet("walk", for: look) else { return nil }
        return crop(sheet, direction: direction, column: column)
    }

    static func crop(_ sheet: CGImage, direction: Int, column: Int) -> UIImage? {
        guard let frame = sheet.cropping(to: CGRect(x: column * frameWidth, y: direction * frameHeight, width: frameWidth, height: frameHeight))
        else { return nil }
        return UIImage(cgImage: frame)
    }

    /// Makes the textures the scene uses: "hero" (breathing and walking) and "hero_attack" (the strikes).
    static func registerTextures(for look: Appearance) {
        if let walk = sheet("walk", for: look) { Art.register(walk, as: "hero") }
        if let attack = sheet("attack", for: look) { Art.register(attack, as: "hero_attack") }
    }

    /// The sheet's own pixels, untouched (premultiplied alpha is fine: every pixel is fully solid or empty).
    private static func pixels(of image: CGImage, width: Int, height: Int) -> [UInt8] {
        var buffer = [UInt8](repeating: 0, count: width * height * 4)
        buffer.withUnsafeMutableBytes { raw in
            guard let context = CGContext(data: raw.baseAddress, width: width, height: height, bitsPerComponent: 8,
                                          bytesPerRow: width * 4, space: CGColorSpaceCreateDeviceRGB(),
                                          bitmapInfo: CGImageAlphaInfo.premultipliedLast.rawValue) else { return }
            context.draw(image, in: CGRect(x: 0, y: 0, width: width, height: height))
        }
        return buffer
    }
}
