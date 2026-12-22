import CoreGraphics
import UIKit

/// How the player's adventurer looks: chosen in the character creator and kept in the save.
struct Appearance: Codable, Equatable {
    var name = "Wren"
    var female = false
    var skin = 1
    var hair = 0
    var hood = 0
    var tunic = 0
    var pants = 0
    var boots = 0

    typealias RGB = (CGFloat, CGFloat, CGFloat)

    static let skins: [RGB] = [(255, 218, 186), (236, 186, 148), (206, 148, 108), (164, 106, 72), (112, 72, 50)]
    static let hairs: [RGB] = [(110, 64, 40), (44, 34, 38), (232, 196, 110), (196, 84, 44), (222, 222, 230), (70, 110, 200)]
    static let hoods: [RGB] = [(52, 116, 98), (156, 50, 56), (52, 86, 160), (110, 66, 150), (96, 98, 112), (128, 86, 52), (44, 44, 56)]
    static let tunics: [RGB] = [(176, 78, 58), (222, 202, 160), (70, 112, 172), (92, 150, 82), (130, 76, 150), (50, 50, 60)]
    static let pantsColors: [RGB] = [(84, 66, 58), (52, 50, 62), (150, 120, 90), (60, 72, 112)]
    static let bootColors: [RGB] = [(110, 70, 42), (46, 40, 44), (162, 122, 82)]

    enum Part: String, CaseIterable, Identifiable {
        case skin, hair, hood, tunic, pants, boots

        var id: String { rawValue }
        var title: String {
            switch self {
            case .skin: return "Skin"
            case .hair: return "Hair"
            case .hood: return "Hood"
            case .tunic: return "Tunic"
            case .pants: return "Pants"
            case .boots: return "Boots"
            }
        }

        var palette: [RGB] {
            switch self {
            case .skin: return Appearance.skins
            case .hair: return Appearance.hairs
            case .hood: return Appearance.hoods
            case .tunic: return Appearance.tunics
            case .pants: return Appearance.pantsColors
            case .boots: return Appearance.bootColors
            }
        }
    }

    subscript(part: Part) -> Int {
        get {
            switch part {
            case .skin: return skin
            case .hair: return hair
            case .hood: return hood
            case .tunic: return tunic
            case .pants: return pants
            case .boots: return boots
            }
        }
        set {
            let value = ((newValue % part.palette.count) + part.palette.count) % part.palette.count
            switch part {
            case .skin: skin = value
            case .hair: hair = value
            case .hood: hood = value
            case .tunic: tunic = value
            case .pants: pants = value
            case .boots: boots = value
            }
        }
    }

    func color(of part: Part) -> RGB {
        let palette = part.palette
        return palette[min(max(self[part], 0), palette.count - 1)]
    }

    static func random() -> Appearance {
        var look = Appearance()
        look.female = Bool.random()
        for part in Part.allCases { look[part] = Int.random(in: 0..<part.palette.count) }
        look.name = look.female ? ["Ivy", "Nora", "Lyra", "Mira", "Tess"].randomElement()! : ["Wren", "Finn", "Rowan", "Ash", "Kael"].randomElement()!
        return look
    }
}

/// Tints the grey layers of the character sheets with the player's colours and stacks them.
///
/// The art (tools/build_art.py) paints every body part in light grey on its own sheet, plus a
/// "fixed" sheet with the outline, eyes, belt and tools. The layers never overlap, so stacking is a sum.
enum HeroArt {
    static let frame = 40
    private static let grey: CGFloat = 234

    /// Sheet kinds: "walk" (8 rows x 6 frames) and "attack" (8 rows x 27 frames: 3 swing phases per tool and level).
    static func sheet(_ kind: String, for look: Appearance) -> CGImage? {
        let prefix = "hero_\(look.female ? "f" : "m")_\(kind)_"
        guard let base = UIImage(named: prefix + "fixed")?.cgImage else { return nil }
        let width = base.width
        let height = base.height
        var out = pixels(of: base, width: width, height: height)
        for part in Appearance.Part.allCases {
            guard let image = UIImage(named: prefix + part.rawValue)?.cgImage else { continue }
            let layer = pixels(of: image, width: width, height: height)
            let tint = look.color(of: part)
            let factors = (tint.0 / grey, tint.1 / grey, tint.2 / grey)
            var i = 0
            while i < layer.count {
                if layer[i + 3] > 0 {
                    out[i] = UInt8(min(255, CGFloat(layer[i]) * factors.0))
                    out[i + 1] = UInt8(min(255, CGFloat(layer[i + 1]) * factors.1))
                    out[i + 2] = UInt8(min(255, CGFloat(layer[i + 2]) * factors.2))
                    out[i + 3] = layer[i + 3]
                }
                i += 4
            }
        }
        let data = Data(out) as CFData
        guard let provider = CGDataProvider(data: data) else { return nil }
        return CGImage(width: width, height: height, bitsPerComponent: 8, bitsPerPixel: 32, bytesPerRow: width * 4,
                       space: CGColorSpaceCreateDeviceRGB(),
                       bitmapInfo: CGBitmapInfo(rawValue: CGImageAlphaInfo.premultipliedLast.rawValue),
                       provider: provider, decode: nil, shouldInterpolate: false, intent: .defaultIntent)
    }

    /// One frame of the walk sheet, for the creator's preview.
    static func preview(_ look: Appearance, direction: Int, column: Int = 0) -> UIImage? {
        guard let sheet = sheet("walk", for: look),
              let frame = sheet.cropping(to: CGRect(x: column * HeroArt.frame, y: direction * HeroArt.frame, width: HeroArt.frame, height: HeroArt.frame))
        else { return nil }
        return UIImage(cgImage: frame)
    }

    /// Makes the textures the scene uses: "hero" (walking) and "hero_attack" (swings).
    static func registerTextures(for look: Appearance) {
        if let walk = sheet("walk", for: look) { Art.register(walk, as: "hero") }
        if let attack = sheet("attack", for: look) { Art.register(attack, as: "hero_attack") }
    }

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
