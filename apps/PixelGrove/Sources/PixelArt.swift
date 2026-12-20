import SpriteKit
import UIKit

/// Turns tiny text drawings into crisp pixel-art textures, so the game needs no image files.
enum PixelArt {
    static let palette: [Character: UInt32] = [
        "K": 0x1A1C2C, // outline
        "S": 0xF4C29A, // skin
        "H": 0x8B4A2B, // hair
        "R": 0xB13E53, // scarf
        "B": 0x3B5DC9, // tunic
        "Y": 0xFFCD75, // gold
        "N": 0x5D3A1A, // boots
        "W": 0xFFFFFF,
        "M": 0xA14FD1, // slime
        "m": 0x5E2A8A, // slime shade
        "D": 0x1F7A4A, // leaves
        "d": 0x15503A, // leaves shade
        "L": 0x6FD86A, // leaves light
        "T": 0x6B3E26, // trunk
        "G": 0x94B0C2, // stone
        "g": 0x566C86, // stone shade
        "C": 0x73EFF7, // crystal
        "c": 0x2A9FD6, // crystal shade
        "P": 0xEF7D57 // petals
    ]

    static func color(_ hex: UInt32, alpha: CGFloat = 1) -> UIColor {
        UIColor(
            red: CGFloat((hex >> 16) & 0xFF) / 255,
            green: CGFloat((hex >> 8) & 0xFF) / 255,
            blue: CGFloat(hex & 0xFF) / 255,
            alpha: alpha
        )
    }

    static func render(width: Int, height: Int, draw: (CGContext) -> Void) -> UIImage {
        let format = UIGraphicsImageRendererFormat()
        format.scale = 1
        format.opaque = false
        let renderer = UIGraphicsImageRenderer(size: CGSize(width: width, height: height), format: format)
        return renderer.image { context in
            context.cgContext.setShouldAntialias(false)
            draw(context.cgContext)
        }
    }

    static func fill(_ context: CGContext, _ hex: UInt32, _ x: CGFloat, _ y: CGFloat, _ width: CGFloat = 1, _ height: CGFloat = 1) {
        context.setFillColor(color(hex).cgColor)
        context.fill(CGRect(x: x, y: y, width: width, height: height))
    }

    /// Draws a text sprite; `solid` paints every pixel in one color (used for hit flashes).
    static func draw(_ rows: [String], in context: CGContext, at origin: CGPoint, solid: UInt32? = nil) {
        for (y, row) in rows.enumerated() {
            for (x, char) in row.enumerated() {
                guard let hex = palette[char] else { continue }
                fill(context, solid ?? hex, origin.x + CGFloat(x), origin.y + CGFloat(y))
            }
        }
    }

    static func texture(_ rows: [String], solid: UInt32? = nil) -> SKTexture {
        let width = rows.map { $0.count }.max() ?? 1
        let image = render(width: width, height: rows.count) { context in
            draw(rows, in: context, at: .zero, solid: solid)
        }
        return pixelTexture(image)
    }

    static func pixelTexture(_ image: UIImage) -> SKTexture {
        let texture = SKTexture(image: image)
        texture.filteringMode = .nearest
        return texture
    }

    /// Soft radial blob, used for the vignette and drifting cloud shadows.
    static func radialTexture(size: Int, inner: UIColor, outer: UIColor, innerStop: CGFloat) -> SKTexture {
        let image = render(width: size, height: size) { context in
            let colors = [inner.cgColor, outer.cgColor] as CFArray
            guard let gradient = CGGradient(colorsSpace: CGColorSpaceCreateDeviceRGB(), colors: colors, locations: [innerStop, 1]) else { return }
            let center = CGPoint(x: size / 2, y: size / 2)
            context.drawRadialGradient(
                gradient,
                startCenter: center, startRadius: 0,
                endCenter: center, endRadius: CGFloat(size) / 2,
                options: [.drawsAfterEndLocation]
            )
        }
        return SKTexture(image: image)
    }
}

enum Facing {
    case up, down, left, right

    var vector: CGVector {
        switch self {
        case .up: return CGVector(dx: 0, dy: 1)
        case .down: return CGVector(dx: 0, dy: -1)
        case .left: return CGVector(dx: -1, dy: 0)
        case .right: return CGVector(dx: 1, dy: 0)
        }
    }

    var angle: CGFloat { atan2(vector.dy, vector.dx) }
}

enum Sprites {
    private static let frontBody = [
        "................",
        ".....KKKKKK.....",
        "....KHHHHHHK....",
        "...KHHHHHHHHK...",
        "...KHSSSSSSHK...",
        "...KSKSSSSKSK...",
        "...KSSSSSSSSK...",
        "....KRRRRRRK....",
        "...KBRRBBBBBK...",
        "..KSKBBBBBBKSK..",
        "..KSKYYYYYYKSK..",
        "...KKBBBBBBKK...",
        "....KBBKKBBK...."
    ]
    private static let backBody = [
        "................",
        ".....KKKKKK.....",
        "....KHHHHHHK....",
        "...KHHHHHHHHK...",
        "...KHHHHHHHHK...",
        "...KHHHHHHHHK...",
        "...KKHHHHHHKK...",
        "....KRRRRRRK....",
        "...KBBBBBRRBK...",
        "..KSKBBBBRRKSK..",
        "..KSKYYYYYYKSK..",
        "...KKBBBBBBKK...",
        "....KBBKKBBK...."
    ]
    private static let sideBody = [
        "................",
        ".....KKKKK......",
        "....KHHHHHK.....",
        "...KHHHHHHHK....",
        "...KHHHSSSSK....",
        "...KHHSSSKSK....",
        "...KHSSSSSSK....",
        "...KRRRRRRK.....",
        "..KRRKBBBBK.....",
        "..KK.KBSSBK.....",
        ".....KYYYYK.....",
        ".....KBBBBK.....",
        ".....KBBBBK....."
    ]
    private static let frontLegs = [
        ["....KNNKKNNK....", "....KNNKKNNK....", "....KKKKKKKK...."],
        ["....KNNKKBBK....", "....KKKKKNNK....", ".........KKK...."],
        ["....KBBKKNNK....", "....KNNKKKKK....", "....KKK........."]
    ]
    private static let sideLegs = [
        [".....KNNNNK.....", ".....KNNNNK.....", ".....KKKKKK....."],
        ["....KNK.KNNK....", "....KK...KKK....", "................"],
        ["....KNNK.KNK....", "....KKK...KK....", "................"]
    ]

    private static func frames(_ body: [String], _ legs: [[String]]) -> [SKTexture] {
        legs.map { PixelArt.texture(body + $0) }
    }

    private static let heroFront = frames(frontBody, frontLegs)
    private static let heroBack = frames(backBody, frontLegs)
    private static let heroSide = frames(sideBody, sideLegs)

    /// step 0 is standing still, 1 and 2 are the two walking strides.
    static func hero(_ facing: Facing, step: Int) -> SKTexture {
        switch facing {
        case .down: return heroFront[step]
        case .up: return heroBack[step]
        case .left, .right: return heroSide[step]
        }
    }

    private static let slimeRows = [
        "......KKKK......",
        "....KKMMMMKK....",
        "...KMMMMMMMMK...",
        "..KMWWMMMMMMMK..",
        "..KMWMMMMMMMMK..",
        ".KMMMMKMMKMMMMK.",
        ".KMMMMKMMKMMMMK.",
        ".KMMMMMMMMMMMMK.",
        ".KmMMMMMMMMMMmK.",
        "..KmmmmmmmmmmK..",
        "...KKKKKKKKKK..."
    ]
    static let slime = PixelArt.texture(slimeRows)
    static let slimeFlash = PixelArt.texture(slimeRows, solid: 0xFFFFFF)

    static let sword = PixelArt.texture([
        "..W..",
        ".WCW.",
        ".WCW.",
        ".WCW.",
        ".WCW.",
        ".WCW.",
        ".WCW.",
        "KYYYK",
        "..N..",
        "..N..",
        "..K.."
    ])

    static let tree = [
        "....KKKKKKK.....",
        "..KKdDDDDDDKK...",
        ".KdDDDLDDDDDDK..",
        "KdDDLLDDDDDDDDK.",
        "KdDDDDDDDDLDDDDK",
        "KdDDDDDDDLLDDDDK",
        "KdDDLDDDDDDDDDdK",
        "KddDLLDDDDDDDDdK",
        ".KdDDDDDDDDDDdK.",
        ".KddDDDDDDDddK..",
        "..KKddddddKKK...",
        "....KKTTTTK.....",
        ".....KTTTK......",
        ".....KTTTK......",
        "....KTTTTTK.....",
        ".....KKKKK......"
    ]

    static let rock = [
        ".....KKKKK......",
        "....KGGWGGKK....",
        "...KGGGGGGGgK...",
        "...KGGGGGGggK...",
        "..KgGGGGGGGggK..",
        "..KggGGGGGgggK..",
        "..KgggggggggK...",
        "...KKKKKKKKK...."
    ]

    static let trees: [SKTexture] = [
        ProceduralArt.tree(tones: ProceduralArt.leafTones[0], seed: 1),
        ProceduralArt.tree(tones: ProceduralArt.leafTones[1], seed: 2),
        ProceduralArt.tree(tones: ProceduralArt.leafTones[0], seed: 3),
        ProceduralArt.tree(tones: ProceduralArt.leafTones[2], seed: 4)
    ]
    static let rocks: [SKTexture] = [ProceduralArt.rock(seed: 1), ProceduralArt.rock(seed: 2)]
    static let stump = PixelArt.texture([
        "..KKKK..",
        ".KYTTYK.",
        ".KTYYTK.",
        "KKKKKKKK"
    ])

    static let axe = PixelArt.texture([
        ".KKKKKKK",
        "KGWGGKTK",
        "KGGGGKTK",
        "KgGGGKTK",
        ".KKKKKTK",
        ".....KTK",
        ".....KTK",
        ".....KTK",
        ".....KTK",
        ".....KNK",
        ".....KKK"
    ])

    static let wood = PixelArt.texture([
        "..KKKKK.",
        ".KTTTTTK",
        "KYTNTTTK",
        "KTYTTTTK",
        ".KTTTTTK",
        "..KKKKK."
    ])

    static let stone = PixelArt.texture([
        ".KKKK.",
        "KGWGGK",
        "KGGGgK",
        "KgGggK",
        ".KKKK."
    ])

    static let gel = PixelArt.texture([
        "..KK..",
        ".KMMK.",
        "KMWMMK",
        "KMMMmK",
        ".KmmK."
    ])

    static let pad = PixelArt.texture([
        "...KKKKKKKKKK...",
        "..KGGGGGGGGGGK..",
        ".KGgggggggggGGK.",
        "KGgYYYYYYYYYYgGK",
        "KGgYccccccccYgGK",
        "KGgYccccccccYgGK",
        ".KGYYYYYYYYYYGK.",
        "..KGGGGGGGGGGK..",
        "...KKKKKKKKKK..."
    ])

    static let gem = PixelArt.texture([
        "..KKK..",
        ".KCWCK.",
        "KCWCCcK",
        "KCCCCcK",
        "KcCCCcK",
        ".KcCcK.",
        "..KcK..",
        "...K..."
    ])

    private static let heartRows = [
        ".RR.RR.",
        "RWRRRRR",
        "RRRRRRR",
        ".RRRRR.",
        "..RRR..",
        "...R..."
    ]
    static let heart = PixelArt.texture(heartRows)
    static let emptyHeart = PixelArt.texture(heartRows, solid: 0x333C57)

    static let flowers = [
        PixelArt.texture([".W.", "WYW", ".W.", ".L.", ".L."]),
        PixelArt.texture([".P.", "PYP", ".P.", ".L.", "LL."]),
        PixelArt.texture(["Y.Y", ".Y.", ".L.", "LL."]),
        PixelArt.texture([".L...L.", ".LL.LL.", "LDLLDLL", "DDLDDLD"]),
        PixelArt.texture(["..L..", "L.L.L", "LDLDL", "DDDDD"])
    ]

    static let shadow = PixelArt.texture([".KKKKKKKK.", "KKKKKKKKKK", ".KKKKKKKK."])
    static let spark = PixelArt.texture(["WW", "WW"])
    static let firefly = PixelArt.texture([".Y.", "YWY", ".Y."])
    static let leaf = PixelArt.texture(["LLD", "DL."])

    static let slash: SKTexture = {
        let image = PixelArt.render(width: 32, height: 32) { context in
            let center = CGPoint(x: 16, y: 16)
            context.setLineCap(.butt)
            context.setStrokeColor(UIColor.white.cgColor)
            context.setLineWidth(3)
            context.addArc(center: center, radius: 13, startAngle: -1.2, endAngle: 1.2, clockwise: false)
            context.strokePath()
            context.setStrokeColor(PixelArt.color(0x73EFF7).cgColor)
            context.setLineWidth(1)
            context.addArc(center: center, radius: 10, startAngle: -0.9, endAngle: 0.9, clockwise: false)
            context.strokePath()
        }
        return PixelArt.pixelTexture(image)
    }()
}
