import CoreGraphics
import UIKit

/// A part of the adventurer that has a style and a colour picked in the character creator.
enum LookSlot: String, CaseIterable, Identifiable {
    case face, hair, head, top, bottom, shoes, cape

    var id: String { rawValue }

    var title: String {
        switch self {
        case .face: return "Face"
        case .hair: return "Hair"
        case .head: return "Head"
        case .top: return "Top"
        case .bottom: return "Bottom"
        case .shoes: return "Shoes"
        case .cape: return "Back gear"
        }
    }

    /// Style file names (tools/build_hero.py) and the names shown to the player.
    var styles: [(file: String, title: String)] {
        switch self {
        case .face:
            return [("classic", "Classic"), ("bright", "Big eyes"), ("narrow", "Narrow eyes"), ("sleepy", "Sleepy"),
                    ("freckles", "Freckles"), ("beard", "Beard"), ("moustache", "Moustache"), ("scar", "Scar"), ("blush", "Blush")]
        case .hair:
            return [("short", "Short"), ("messy", "Messy"), ("long", "Long"), ("ponytail", "Ponytail"), ("braid", "Braid"),
                    ("bun", "Bun"), ("spiky", "Spiky"), ("bob", "Bob"), ("bald", "Bald")]
        case .head:
            return [("none", "Nothing"), ("hood", "Hood"), ("hat", "Hat"), ("bandana", "Bandana"), ("cap", "Cap"), ("circlet", "Circlet")]
        case .top:
            return [("tunic", "Tunic"), ("tshirt", "T-shirt"), ("tank", "Tank top"), ("vest", "Vest"), ("sweater", "Sweater"),
                    ("bikini", "Bikini top"), ("armor", "Armor"), ("bare", "Nothing"), ("coat", "Long coat")]
        case .bottom:
            return [("pants", "Pants"), ("shorts", "Shorts"), ("skirt", "Skirt"), ("longskirt", "Long skirt"),
                    ("trunks", "Swim trunks"), ("bikini", "Bikini")]
        case .shoes:
            return [("boots", "Boots"), ("tallboots", "Tall boots"), ("shoes", "Shoes"), ("sandals", "Sandals"), ("barefoot", "Barefoot")]
        case .cape:
            return [("none", "Nothing"), ("cape", "Cape"), ("scarf", "Scarf")]
        }
    }

    /// Colours to pick from; the face uses the hair colour for brows and beards, so it has none of its own.
    var palette: [Appearance.RGB] {
        switch self {
        case .face: return []
        case .hair: return Appearance.hairs
        case .head, .cape: return Appearance.cloth
        case .top: return Appearance.cloth
        case .bottom: return Appearance.cloth
        case .shoes: return Appearance.leather
        }
    }
}

/// How the player's adventurer looks: chosen in the character creator and kept in the save.
struct Appearance: Codable, Equatable {
    var name = "Wren"
    var female = false
    var skin = 1
    // Colours (the old names are kept so older saves still load).
    var hair = 0
    var hood = 0
    var tunic = 0
    var pants = 0
    var boots = 0
    var capeColor = 0
    // Styles.
    var face = 0
    var hairStyle = 0
    var headwear = 1
    var top = 0
    var bottom = 0
    var shoes = 0
    var cape = 1

    typealias RGB = (CGFloat, CGFloat, CGFloat)

    static let skins: [RGB] = [(255, 222, 196), (240, 196, 160), (222, 168, 126), (196, 136, 96), (160, 104, 70), (122, 78, 52), (88, 58, 42)]
    static let hairs: [RGB] = [(110, 64, 40), (44, 34, 38), (232, 196, 110), (196, 84, 44), (222, 222, 230), (70, 110, 200),
                               (150, 96, 60), (236, 120, 170), (90, 170, 110), (130, 80, 170)]
    static let cloth: [RGB] = [(52, 116, 98), (176, 78, 58), (52, 86, 160), (110, 66, 150), (96, 98, 112), (128, 86, 52),
                               (44, 44, 56), (222, 202, 160), (92, 150, 82), (226, 170, 60), (220, 110, 150), (60, 160, 180),
                               (236, 236, 240), (150, 40, 60)]
    static let leather: [RGB] = [(110, 70, 42), (46, 40, 44), (162, 122, 82), (120, 50, 40), (70, 80, 110), (200, 190, 170)]

    init() {}

    enum CodingKeys: String, CodingKey {
        case name, female, skin, hair, hood, tunic, pants, boots, capeColor, face, hairStyle, headwear, top, bottom, shoes, cape
    }

    init(from decoder: Decoder) throws {
        let values = try decoder.container(keyedBy: CodingKeys.self)
        name = try values.decodeIfPresent(String.self, forKey: .name) ?? "Wren"
        female = try values.decodeIfPresent(Bool.self, forKey: .female) ?? false
        skin = try values.decodeIfPresent(Int.self, forKey: .skin) ?? 1
        hair = try values.decodeIfPresent(Int.self, forKey: .hair) ?? 0
        hood = try values.decodeIfPresent(Int.self, forKey: .hood) ?? 0
        tunic = try values.decodeIfPresent(Int.self, forKey: .tunic) ?? 0
        pants = try values.decodeIfPresent(Int.self, forKey: .pants) ?? 0
        boots = try values.decodeIfPresent(Int.self, forKey: .boots) ?? 0
        // Saves from before the wardrobe: a hooded adventurer with a cape the colour of the hood.
        capeColor = try values.decodeIfPresent(Int.self, forKey: .capeColor) ?? hood
        face = try values.decodeIfPresent(Int.self, forKey: .face) ?? 0
        hairStyle = try values.decodeIfPresent(Int.self, forKey: .hairStyle) ?? (female ? 4 : 0)
        headwear = try values.decodeIfPresent(Int.self, forKey: .headwear) ?? 1
        top = try values.decodeIfPresent(Int.self, forKey: .top) ?? 0
        bottom = try values.decodeIfPresent(Int.self, forKey: .bottom) ?? 0
        shoes = try values.decodeIfPresent(Int.self, forKey: .shoes) ?? 0
        cape = try values.decodeIfPresent(Int.self, forKey: .cape) ?? 1
    }

    private static func wrap(_ value: Int, _ count: Int) -> Int {
        guard count > 0 else { return 0 }
        return ((value % count) + count) % count
    }

    func style(of slot: LookSlot) -> Int {
        let value: Int
        switch slot {
        case .face: value = face
        case .hair: value = hairStyle
        case .head: value = headwear
        case .top: value = top
        case .bottom: value = bottom
        case .shoes: value = shoes
        case .cape: value = cape
        }
        return Appearance.wrap(value, slot.styles.count)
    }

    mutating func setStyle(_ value: Int, of slot: LookSlot) {
        let v = Appearance.wrap(value, slot.styles.count)
        switch slot {
        case .face: face = v
        case .hair: hairStyle = v
        case .head: headwear = v
        case .top: top = v
        case .bottom: bottom = v
        case .shoes: shoes = v
        case .cape: cape = v
        }
    }

    func colorIndex(of slot: LookSlot) -> Int {
        let value: Int
        switch slot {
        case .face, .hair: value = hair
        case .head: value = hood
        case .top: value = tunic
        case .bottom: value = pants
        case .shoes: value = boots
        case .cape: value = capeColor
        }
        return Appearance.wrap(value, slot.palette.count)
    }

    mutating func setColor(_ value: Int, of slot: LookSlot) {
        let v = Appearance.wrap(value, slot.palette.count)
        switch slot {
        case .face, .hair: hair = v
        case .head: hood = v
        case .top: tunic = v
        case .bottom: pants = v
        case .shoes: boots = v
        case .cape: capeColor = v
        }
    }

    func color(of slot: LookSlot) -> RGB {
        if slot == .face { return color(of: .hair) }
        let palette = slot.palette
        return palette[colorIndex(of: slot)]
    }

    var skinColor: RGB { Appearance.skins[Appearance.wrap(skin, Appearance.skins.count)] }

    func styleName(of slot: LookSlot) -> String { slot.styles[style(of: slot)].title }

    static func random() -> Appearance {
        var look = Appearance()
        look.female = Bool.random()
        look.skin = Int.random(in: 0..<skins.count)
        for slot in LookSlot.allCases {
            look.setStyle(Int.random(in: 0..<slot.styles.count), of: slot)
            if !slot.palette.isEmpty { look.setColor(Int.random(in: 0..<slot.palette.count), of: slot) }
        }
        look.name = look.female ? ["Ivy", "Nora", "Lyra", "Mira", "Tess"].randomElement()! : ["Wren", "Finn", "Rowan", "Ash", "Kael"].randomElement()!
        return look
    }
}

/// Stacks the paper-doll layers of the character sheets, tinted with the player's colours, and outlines them.
///
/// The art (tools/build_hero_rig.py) paints the bare body and every style of every slot in light grey on
/// its own sheet, an "_fx" sheet for the bits that keep their colour (eyes, buckles, metal), and a "_z"
/// sheet with each pixel's depth (red = high byte, green = low byte). Layers are stacked pixel by pixel,
/// the nearest wins, so an arm can pass in front of the coat in one frame and behind it in the next.
enum HeroArt {
    /// Frame size in pixels (and points): the 16-bit hero, about three heads tall.
    /// (tools/build_hero_rig.py --bits=32 makes the taller 32-bit hero: 72 x 100 pixels at 36 x 50 points.)
    static let frameWidth = 44
    static let frameHeight = 60
    /// Pixels from the bottom of a frame to the soles of the feet.
    static let footRow = 5
    static let walkColumns = 20       // 8 breathing + 12 walking
    static let idleFrames = 8
    static let attackFrames = 8
    private static let grey: CGFloat = 234
    private static let outline: (UInt8, UInt8, UInt8) = (34, 22, 36)

    /// Each layer has a file suffix and the colour it is tinted with.
    private static func layers(for look: Appearance) -> [(String, Appearance.RGB)] {
        func file(_ slot: LookSlot) -> String { "\(slot.rawValue)_\(slot.styles[look.style(of: slot)].file)" }
        return [
            ("body_base", look.skinColor),
            (file(.bottom), look.color(of: .bottom)),
            (file(.shoes), look.color(of: .shoes)),
            (file(.top), look.color(of: .top)),
            (file(.cape), look.color(of: .cape)),
            (file(.hair), look.color(of: .hair)),
            (file(.face), look.color(of: .hair)),
            (file(.head), look.color(of: .head)),
        ]
    }

    /// Sheet kinds: "walk" (8 rows x 20 frames) and "attack" (8 rows x 8 frames).
    static func sheet(_ kind: String, for look: Appearance) -> CGImage? {
        let prefix = "hero_\(look.female ? "f" : "m")_\(kind)_"
        guard let base = image(prefix + "body_base_z") else { return nil }
        let width = base.width
        let height = base.height
        let count = width * height
        var out = [UInt8](repeating: 0, count: count * 4)
        var depth = [Int32](repeating: -1, count: count)
        var owner = [Int8](repeating: -1, count: count)
        for (index, (name, tint)) in layers(for: look).enumerated() {
            guard let zImage = image(prefix + name + "_z") else { continue }
            let z = pixels(of: zImage, width: width, height: height)
            let factors = (tint.0 / grey, tint.1 / grey, tint.2 / grey)
            for (suffix, tinted) in [("", true), ("_fx", false)] {
                guard let layerImage = image(prefix + name + suffix) else { continue }
                let layer = pixels(of: layerImage, width: width, height: height)
                for p in 0..<count where layer[p * 4 + 3] > 0 {
                    let d = Int32(z[p * 4]) << 8 | Int32(z[p * 4 + 1])
                    guard d >= depth[p] else { continue }
                    depth[p] = d
                    owner[p] = Int8(index)
                    let i = p * 4
                    if tinted {
                        out[i] = UInt8(min(255, CGFloat(layer[i]) * factors.0))
                        out[i + 1] = UInt8(min(255, CGFloat(layer[i + 1]) * factors.1))
                        out[i + 2] = UInt8(min(255, CGFloat(layer[i + 2]) * factors.2))
                    } else {
                        out[i] = layer[i]
                        out[i + 1] = layer[i + 1]
                        out[i + 2] = layer[i + 2]
                    }
                    out[i + 3] = 255
                }
            }
        }
        addInnerLines(&out, depth: depth, owner: owner, width: width, height: height)
        addOutline(&out, width: width, height: height)
        let data = Data(out) as CFData
        guard let provider = CGDataProvider(data: data) else { return nil }
        return CGImage(width: width, height: height, bitsPerComponent: 8, bitsPerPixel: 32, bytesPerRow: width * 4,
                       space: CGColorSpaceCreateDeviceRGB(),
                       bitmapInfo: CGBitmapInfo(rawValue: CGImageAlphaInfo.premultipliedLast.rawValue),
                       provider: provider, decode: nil, shouldInterpolate: false, intent: .defaultIntent)
    }

    private static func image(_ name: String) -> CGImage? { UIImage(named: name)?.cgImage }

    /// Darkens a pixel where a layer in front of it begins, like an inked line between the clothes.
    private static func addInnerLines(_ out: inout [UInt8], depth: [Int32], owner: [Int8], width: Int, height: Int) {
        var darken = [Bool](repeating: false, count: width * height)
        for y in 0..<height {
            for x in 0..<width {
                let p = y * width + x
                guard owner[p] >= 0 else { continue }
                let fx = x % frameWidth
                let fy = y % frameHeight
                var neighbours: [Int] = []
                if fx > 0 { neighbours.append(p - 1) }
                if fx < frameWidth - 1 { neighbours.append(p + 1) }
                if fy > 0 { neighbours.append(p - width) }
                if fy < frameHeight - 1 { neighbours.append(p + width) }
                for q in neighbours where owner[q] >= 0 && owner[q] != owner[p] && depth[q] > depth[p] + 64 {
                    darken[p] = true
                    break
                }
            }
        }
        for p in 0..<(width * height) where darken[p] {
            out[p * 4] = UInt8(CGFloat(out[p * 4]) * 0.72)
            out[p * 4 + 1] = UInt8(CGFloat(out[p * 4 + 1]) * 0.72)
            out[p * 4 + 2] = UInt8(CGFloat(out[p * 4 + 2]) * 0.72)
        }
    }

    /// Every see-through pixel next to a solid one becomes the outline colour.
    private static func addOutline(_ out: inout [UInt8], width: Int, height: Int) {
        var solid = [Bool](repeating: false, count: width * height)
        for p in 0..<(width * height) { solid[p] = out[p * 4 + 3] == 255 }
        for y in 0..<height {
            for x in 0..<width {
                let p = y * width + x
                guard !solid[p] else { continue }
                // Keep the outline inside each frame, never across two neighbouring frames.
                let fx = x % frameWidth
                let fy = y % frameHeight
                let edge = (fx > 0 && solid[p - 1]) || (fx < frameWidth - 1 && solid[p + 1])
                    || (fy > 0 && solid[p - width]) || (fy < frameHeight - 1 && solid[p + width])
                if edge {
                    out[p * 4] = outline.0
                    out[p * 4 + 1] = outline.1
                    out[p * 4 + 2] = outline.2
                    out[p * 4 + 3] = 255
                }
            }
        }
    }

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

    /// Makes the textures the scene uses: "hero" (breathing and walking) and "hero_attack" (the strike).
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
