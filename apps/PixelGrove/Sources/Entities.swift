import SpriteKit

enum Resource: CaseIterable {
    case wood, stone, gel, gem

    var texture: SKTexture {
        switch self {
        case .wood: return Sprites.wood
        case .stone: return Sprites.stone
        case .gel: return Sprites.gel
        case .gem: return Sprites.gem
        }
    }

    var burstColors: [UInt32] {
        switch self {
        case .wood: return [0xFFCD75, 0x6B3E26]
        case .stone: return [0xFFFFFF, 0x94B0C2]
        case .gel: return [0xFFFFFF, 0xA14FD1]
        case .gem: return [0x73EFF7, 0xFFFFFF]
        }
    }
}

enum Tool: CaseIterable {
    case axe, sword

    var texture: SKTexture { self == .axe ? Sprites.axe : Sprites.sword }
    /// Where the hand holds the tool, so the swing pivots on the handle.
    var grip: CGPoint { self == .axe ? CGPoint(x: 0.81, y: 0) : CGPoint(x: 0.5, y: 0) }
    var title: String { self == .axe ? "AXE CRAFTED!" : "SWORD CRAFTED!" }

    var recipe: [(Resource, Int)] {
        switch self {
        case .axe: return [(.wood, 4), (.stone, 2)]
        case .sword: return [(.wood, 2), (.stone, 3), (.gel, 3)]
        }
    }
}

enum TargetKind {
    case slime, tree, rock

    /// Damage dealt per hit; nil means bare hands.
    func power(of tool: Tool?) -> Int {
        switch (self, tool) {
        case (.slime, .sword?): return 3
        case (.slime, .axe?): return 2
        case (.tree, .axe?): return 3
        case (.rock, .axe?), (.rock, .sword?): return 2
        default: return 1
        }
    }

    /// The best tool the hero owns for this target.
    func bestTool(from tools: Set<Tool>) -> Tool? {
        let preferred: [Tool] = self == .slime ? [.sword, .axe] : self == .tree ? [.axe, .sword] : [.axe, .sword]
        return preferred.first { tools.contains($0) }
    }
}

final class Slime {
    let node = SKNode()
    let body = SKSpriteNode(texture: Sprites.slime)
    var health = 3
    var hopTimer = CGFloat.random(in: 0.2...1.5)
    var isHopping = false

    init(position: CGPoint) {
        node.position = position
        let shadow = SKSpriteNode(texture: Sprites.shadow)
        shadow.alpha = 0.3
        shadow.yScale = 1.2
        node.addChild(shadow)
        body.anchorPoint = CGPoint(x: 0.5, y: 0.1)
        node.addChild(body)
    }

    func resetPose() {
        node.removeAllActions()
        body.removeAllActions()
        body.setScale(1)
        body.position = .zero
        body.texture = Sprites.slime
        isHopping = false
    }
}

/// A tree or rock that can be chopped or mined and grows back later.
final class Harvestable {
    let kind: TargetKind
    let tileX: Int
    let tileY: Int
    let center: CGPoint
    let node: SKSpriteNode
    let shadow = SKSpriteNode(texture: ProceduralArt.groundShadow)
    let stump = SKSpriteNode(texture: Sprites.stump)
    let isDecoration: Bool
    var health = 0
    var isDepleted = false

    var maxHealth: Int { kind == .tree ? 5 : 4 }
    var tile: Tile { kind == .tree ? .tree : .rock }
    var drop: Resource { kind == .tree ? .wood : .stone }

    /// Border trees are decoration only: they block the way but can't be chopped.
    init(kind: TargetKind, tileX: Int, tileY: Int, center: CGPoint, texture: SKTexture, isDecoration: Bool) {
        self.kind = kind
        self.tileX = tileX
        self.tileY = tileY
        self.center = center
        self.isDecoration = isDecoration
        node = SKSpriteNode(texture: texture)
        node.anchorPoint = CGPoint(x: 0.5, y: 0)
        let bottom = center.y - CGFloat(GameMap.tileSize) / 2
        node.position = CGPoint(x: center.x, y: bottom + 1)
        shadow.position = CGPoint(x: center.x + 2, y: bottom + 4)
        if kind == .rock { shadow.xScale = 0.8 }
        stump.position = CGPoint(x: center.x, y: bottom + 4)
        stump.isHidden = true
        health = maxHealth
    }
}

final class Pickup {
    let node = SKNode()
    let resource: Resource
    var age: CGFloat = 0

    init(resource: Resource) {
        self.resource = resource
    }
}

/// A crafting table: standing on it feeds it resources until the tool is made.
final class CraftingPad {
    let tool: Tool
    let node = SKNode()
    var remaining: [Resource: Int] = [:]
    var labels: [Resource: SKLabelNode] = [:]
    let costRow = SKNode()
    let ghost: SKSpriteNode
    var isDone = false

    var isPaid: Bool { remaining.values.allSatisfy { $0 == 0 } }

    init(tool: Tool, position: CGPoint) {
        self.tool = tool
        ghost = SKSpriteNode(texture: tool.texture)
        node.position = position
        let base = SKSpriteNode(texture: Sprites.pad)
        node.addChild(base)

        ghost.alpha = 0.55
        ghost.position = CGPoint(x: 0, y: 14)
        ghost.zRotation = -.pi / 4
        let bob = SKAction.sequence([.moveBy(x: 0, y: 3, duration: 0.7), .moveBy(x: 0, y: -3, duration: 0.7)])
        bob.timingMode = .easeInEaseOut
        ghost.run(.repeatForever(bob))
        node.addChild(ghost)

        let spacing: CGFloat = 15
        let startX = -CGFloat(tool.recipe.count - 1) * spacing / 2
        for (index, entry) in tool.recipe.enumerated() {
            let (resource, amount) = entry
            remaining[resource] = amount
            let x = startX + CGFloat(index) * spacing
            let icon = SKSpriteNode(texture: resource.texture)
            icon.setScale(0.8)
            icon.position = CGPoint(x: x - 3, y: -11)
            costRow.addChild(icon)
            // Labels are drawn large and scaled down so they stay sharp when the camera zooms in.
            let label = SKLabelNode(fontNamed: "Menlo-Bold")
            label.fontSize = 40
            label.setScale(0.15)
            label.horizontalAlignmentMode = .left
            label.verticalAlignmentMode = .center
            label.position = CGPoint(x: x + 2, y: -11)
            label.text = "\(amount)"
            costRow.addChild(label)
            labels[resource] = label
        }
        node.addChild(costRow)
    }
}
