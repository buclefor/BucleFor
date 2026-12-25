import SpriteKit
import UIKit

/// Small procedural textures for shots, blood and shadows.
enum Effects {
    private static func render(_ width: Int, _ height: Int, linear: Bool = false, draw: (CGContext) -> Void) -> SKTexture {
        let format = UIGraphicsImageRendererFormat()
        format.scale = 1
        format.opaque = false
        let image = UIGraphicsImageRenderer(size: CGSize(width: width, height: height), format: format).image { context in
            context.cgContext.setShouldAntialias(linear)
            draw(context.cgContext)
        }
        let texture = SKTexture(image: image)
        texture.filteringMode = linear ? .linear : .nearest
        return texture
    }

    private static func dot(_ context: CGContext, _ x: Int, _ y: Int, _ color: UIColor, _ size: Int = 1) {
        context.setFillColor(color.cgColor)
        context.fill(CGRect(x: x, y: y, width: size, height: size))
    }

    static let shadow = render(30, 10) { context in
        context.setFillColor(UIColor(white: 0, alpha: 0.32).cgColor)
        context.fillEllipse(in: CGRect(x: 0, y: 0, width: 30, height: 10))
    }

    static let pixel = render(2, 2) { context in
        dot(context, 0, 0, .white, 2)
    }

    static let muzzleFlash = render(9, 9) { context in
        let core = UIColor(red: 1, green: 0.95, blue: 0.7, alpha: 1)
        let outer = UIColor(red: 1, green: 0.6, blue: 0.15, alpha: 1)
        for i in 0..<9 {
            dot(context, i, 4, i > 1 && i < 7 ? core : outer)
            dot(context, 4, i, i > 1 && i < 7 ? core : outer)
        }
        dot(context, 2, 2, outer)
        dot(context, 6, 6, outer)
        dot(context, 2, 6, outer)
        dot(context, 6, 2, outer)
        dot(context, 3, 3, core, 3)
    }

    static let glow = render(32, 32, linear: true) { context in
        let colors = [UIColor(red: 1, green: 0.8, blue: 0.4, alpha: 0.9).cgColor, UIColor(red: 1, green: 0.5, blue: 0.1, alpha: 0).cgColor]
        guard let gradient = CGGradient(colorsSpace: CGColorSpaceCreateDeviceRGB(), colors: colors as CFArray, locations: [0, 1]) else { return }
        context.drawRadialGradient(gradient, startCenter: CGPoint(x: 16, y: 16), startRadius: 0,
                                   endCenter: CGPoint(x: 16, y: 16), endRadius: 16, options: [])
    }

    static let vignette = render(256, 256, linear: true) { context in
        let colors = [UIColor.clear.cgColor, UIColor(white: 0, alpha: 0.55).cgColor]
        guard let gradient = CGGradient(colorsSpace: CGColorSpaceCreateDeviceRGB(), colors: colors as CFArray, locations: [0.55, 1]) else { return }
        context.drawRadialGradient(gradient, startCenter: CGPoint(x: 128, y: 128), startRadius: 0,
                                   endCenter: CGPoint(x: 128, y: 128), endRadius: 128, options: [.drawsAfterEndLocation])
    }

    /// Irregular blood splats, drawn pixel by pixel.
    static let bloodSplats: [SKTexture] = (0..<4).map { variant in
        var generator = SystemRandomNumberGenerator()
        return render(24, 16) { context in
            let dark = UIColor(red: 0.32, green: 0.03, blue: 0.04, alpha: 0.95)
            let mid = UIColor(red: 0.48, green: 0.06, blue: 0.06, alpha: 0.95)
            let blobs = 3 + variant
            for _ in 0..<blobs {
                let cx = Int.random(in: 6...18, using: &generator), cy = Int.random(in: 4...11, using: &generator)
                let radius = Int.random(in: 2...4, using: &generator)
                for y in -radius...radius {
                    for x in -radius * 2...radius * 2 where x * x / 4 + y * y <= radius * radius {
                        dot(context, cx + x, cy + y, (x + y) % 3 == 0 ? mid : dark)
                    }
                }
            }
            for _ in 0..<10 {
                dot(context, Int.random(in: 0..<24, using: &generator), Int.random(in: 0..<16, using: &generator), dark)
            }
        }
    }

    static func burst(at point: CGPoint, colors: [UIColor], count: Int, speed: CGFloat, gravity: CGFloat = -120,
                      angle: CGFloat = 0, spread: CGFloat = .pi * 2, z: CGFloat) -> SKEmitterNode {
        let emitter = SKEmitterNode()
        emitter.particleTexture = pixel
        emitter.numParticlesToEmit = count
        emitter.particleBirthRate = 4000
        emitter.particleLifetime = 0.45
        emitter.particleLifetimeRange = 0.25
        emitter.particleSpeed = speed
        emitter.particleSpeedRange = speed * 0.6
        emitter.emissionAngle = angle
        emitter.emissionAngleRange = spread
        emitter.yAcceleration = gravity
        emitter.particleScale = 0.8
        emitter.particleScaleSpeed = -1
        emitter.particleColorBlendFactor = 1
        let times = colors.indices.map { NSNumber(value: Double($0) / Double(max(colors.count - 1, 1))) }
        emitter.particleColorSequence = SKKeyframeSequence(keyframeValues: colors, times: times)
        emitter.position = point
        emitter.zPosition = z
        emitter.run(.sequence([.wait(forDuration: 1), .removeFromParent()]))
        return emitter
    }
}

/// Frames cut from a sprite sheet made by tools/render_people.py: 8 directions by N frames.
struct SpriteSheet {
    static let frameSize: CGFloat = 84
    let frames: [[SKTexture]]

    init(name: String) {
        guard let sheet = CityMap.texture(name) else {
            frames = Array(repeating: [SKTexture()], count: 8)
            return
        }
        let size = sheet.size()
        let columns = Int(size.width / Self.frameSize)
        let unitWidth = Self.frameSize / size.width, unitHeight = Self.frameSize / size.height
        frames = (0..<8).map { row in
            (0..<columns).map { column in
                let rect = CGRect(x: CGFloat(column) * unitWidth, y: 1 - CGFloat(row + 1) * unitHeight, width: unitWidth, height: unitHeight)
                let texture = SKTexture(rect: rect, in: sheet)
                texture.filteringMode = .nearest
                return texture
            }
        }
    }

    /// Row 0 faces the camera (south) and each next row turns 45 degrees toward the east.
    static func direction(for vector: CGVector) -> Int {
        // Screen y grows upward, so "south" is negative y.
        let angle = atan2(vector.dx, -vector.dy)
        let index = Int((angle / (.pi / 4)).rounded())
        return (index + 8) % 8
    }

    func frame(direction: Int, column: Int) -> SKTexture {
        let row = frames[direction % 8]
        return row[min(max(column, 0), row.count - 1)]
    }
}
