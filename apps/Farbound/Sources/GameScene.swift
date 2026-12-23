import SpriteKit
import UIKit

private final class Resource {
    let kind: ResourceKind
    let tile: Int
    let node: SKSpriteNode
    var health: Int

    init(kind: ResourceKind, tile: Int, node: SKSpriteNode) {
        self.kind = kind
        self.tile = tile
        self.node = node
        health = kind.health
    }
}

private final class Enemy {
    let kind: EnemyKind
    let level: Int
    let tile: Int
    let node = SKNode()
    let body = SKSpriteNode()
    let label: SKLabelNode
    let frames: [SKTexture]
    var health: CGFloat
    let maxHealth: CGFloat
    var clock = CGFloat.random(in: 0...1)
    var hopPhase = CGFloat.random(in: 0...1)
    var heading = CGVector.zero
    var knockback = CGVector.zero
    var thinkTimer: CGFloat = 0
    var dashTimer = CGFloat.random(in: 1...3)
    var dashing: CGFloat = 0

    init(kind: EnemyKind, level: Int, tile: Int) {
        self.kind = kind
        self.level = level
        self.tile = tile
        health = Progress.enemyHealth(kind, level: level)
        maxHealth = health
        frames = Art.frames(kind.textureName, frameWidth: kind.frameSize.width, frameHeight: kind.frameSize.height)
        label = GameScene.pixelLabel("Lv \(level)", size: 7)
    }
}

private final class DropNode {
    let item: ItemKind
    let node = SKNode()
    let icon: SKSpriteNode
    var age: CGFloat = 0
    var flying = false
    var flySpeed: CGFloat = 60

    init(item: ItemKind) {
        self.item = item
        icon = SKSpriteNode(texture: Art.texture(item.textureName))
    }
}

/// A little glowing orb of experience that flies to the hero.
private final class Orb {
    let node: SKSpriteNode
    let value: Int
    var age: CGFloat = 0
    var speed: CGFloat = 40

    init(node: SKSpriteNode, value: Int) {
        self.node = node
        self.value = value
    }
}

final class GameScene: SKScene {
    private let state: GameState
    private let world = SKNode()
    private let cameraNode = SKCameraNode()

    // Hero: 8 rows of directions (0 faces the camera, 2 faces right), columns breathing 0-7 and walk 8-19.
    private static let heroSize = CGSize(width: HeroArt.frameWidth, height: HeroArt.frameHeight)
    private static let attackFrameCount = HeroArt.attackFrames
    /// When each of the eight strike frames starts; the blow lands at the start of frame 4.
    private static let attackTimes: [CGFloat] = [0, 0.04, 0.08, 0.12, 0.15, 0.19, 0.25, 0.31]
    private static let impactFrame = 4
    private static let attackLength: CGFloat = 0.37
    private let hero = SKNode()
    private let heroBody = SKSpriteNode()
    /// The tool, drawn behind or in front of the body depending on the frame.
    private let toolBack = SKSpriteNode()
    private let toolFront = SKSpriteNode()
    private let heroFrames: [[SKTexture]] = (0..<8).map {
        Art.frames("hero", frameWidth: CGFloat(HeroArt.frameWidth), frameHeight: CGFloat(HeroArt.frameHeight), row: $0)
    }
    /// Attack frames: [direction][8 strike frames].
    private let attackFrames: [[SKTexture]] = (0..<8).map {
        Art.frames("hero_attack", frameWidth: CGFloat(HeroArt.frameWidth), frameHeight: CGFloat(HeroArt.frameHeight), row: $0)
    }
    /// Tool frames: [direction][8 strike frames for each tool and level].
    private let toolBackFrames: [[SKTexture]] = (0..<8).map {
        Art.frames("hero_tool_back", frameWidth: CGFloat(HeroArt.frameWidth), frameHeight: CGFloat(HeroArt.frameHeight), row: $0)
    }
    private let toolFrontFrames: [[SKTexture]] = (0..<8).map {
        Art.frames("hero_tool_front", frameWidth: CGFloat(HeroArt.frameWidth), frameHeight: CGFloat(HeroArt.frameHeight), row: $0)
    }
    private let slashFrames: [[SKTexture]] = (0..<8).map { Art.frames("slash", frameWidth: 96, frameHeight: 96, row: $0) }
    private var attackClock: CGFloat = 1
    private var attackColumn = 0
    private let baseSpeed: CGFloat = 78
    static let spawn = CGPoint(x: 10, y: -14)
    private let spawnPoint = GameScene.spawn
    private var velocity = CGVector.zero
    private var moveInput = CGVector.zero
    private var walkDistance: CGFloat = 0
    private var dustDistance: CGFloat = 0
    private var idleClock: CGFloat = 0
    private var facing = 0
    private var actionCooldown: CGFloat = 0
    private var invulnerable: CGFloat = 0
    private var isDown = false

    // World
    private var unlocked: Set<Int>
    private let landRenderer: LandRenderer
    private var firstLand: LandRenderer.Result?
    private var landSprite = SKSpriteNode()
    private var landMask: [Bool] = []
    private var biomeMap: [UInt8] = []
    private var isRebuildingLand = false
    private var publishTimer: CGFloat = 0
    private var ghosts: [Int: SKSpriteNode] = [:]
    private var lockSigns: [Int: SKSpriteNode] = [:]
    private var resources: [Resource] = []
    private var enemies: [Enemy] = []
    private var drops: [DropNode] = []
    private var orbs: [Orb] = []
    private var regrowTimers: [Int: CGFloat] = [:]
    private var enemyTimers: [Int: CGFloat] = [:]
    private var waveTimer: CGFloat = 0
    private var offerTimer: CGFloat = 0
    private var shake: CGFloat = 0
    private var shakeStrength: CGFloat = 2
    private var hitStop: CGFloat = 0
    private var hintTimer: CGFloat = 0
    private var musicTimer: CGFloat = 0
    private var musicCandidate: Biome?
    private var musicCandidateTime: CGFloat = 0

    // The campfire on the home tile heals the hero nearby.
    private let campfire = SKSpriteNode()
    private let campfirePosition = CGPoint(x: 46, y: 24)
    private var healTimer: CGFloat = 0

    // The merchant's stall and the forge stand on the home tile too.
    private let shopPosition = CGPoint(x: -88, y: 44)
    private let forgePosition = CGPoint(x: 100, y: 70)
    /// Buildings: where they stand, how big they are to bump into, and how much room to keep clear around them.
    private var landmarks: [(point: CGPoint, radius: CGFloat, clearance: CGFloat)] {
        [(campfirePosition, 9, 44), (shopPosition, 24, 60), (forgePosition, 21, 52)]
    }

    // Controls
    private var joystickTouch: UITouch?
    private var joystickOrigin = CGPoint.zero
    private let joystickRing = SKShapeNode(circleOfRadius: 26)
    private let joystickKnob = SKShapeNode(circleOfRadius: 10)

    private var lastUpdate: TimeInterval = 0
    private var isSetUp = false
    private let tapHaptic = UIImpactFeedbackGenerator(style: .light)
    private let hurtHaptic = UIImpactFeedbackGenerator(style: .medium)

    init(size: CGSize, state: GameState, renderer: LandRenderer, land: LandRenderer.Result) {
        self.state = state
        landRenderer = renderer
        firstLand = land
        unlocked = state.unlockedTiles
        super.init(size: size)
        scaleMode = .resizeFill
    }

    required init?(coder aDecoder: NSCoder) {
        fatalError("init(coder:) is not supported")
    }

    /// Crisp text in the pixel font: drawn large and scaled down so it stays sharp when the camera zooms in.
    static func pixelLabel(_ text: String, size: CGFloat, color: UIColor = .white) -> SKLabelNode {
        let label = SKLabelNode(fontNamed: PixelStyle.fontName)
        label.text = Loc.tr(text)
        label.fontSize = size * 4
        label.fontColor = color
        label.setScale(0.25)
        label.verticalAlignmentMode = .baseline
        label.horizontalAlignmentMode = .center
        return label
    }

    // MARK: - Setup

    override func didMove(to view: SKView) {
        guard !isSetUp else { return }
        isSetUp = true
        backgroundColor = UIColor(red: 0.36, green: 0.76, blue: 0.94, alpha: 1)
        addChild(world)
        addChild(cameraNode)
        camera = cameraNode

        if let result = firstLand { apply(result, animated: false) }
        firstLand = nil
        for index in 0..<World.tileCount where !unlocked.contains(index) {
            let ghost = SKSpriteNode(texture: Art.texture("tile_ghost"))
            ghost.position = World.center(of: index)
            ghost.zPosition = 1
            world.addChild(ghost)
            ghosts[index] = ghost
        }
        refreshLocks()

        campfire.anchorPoint = CGPoint(x: 0.5, y: 2.5 / 30)
        campfire.size = CGSize(width: 26, height: 30)
        campfire.position = campfirePosition
        campfire.zPosition = depth(campfirePosition.y)
        campfire.run(.repeatForever(.animate(with: Art.frames("campfire", frameWidth: 26, frameHeight: 30), timePerFrame: 0.14)))
        let glow = SKShapeNode(circleOfRadius: 30)
        glow.fillColor = UIColor(red: 1, green: 0.6, blue: 0.2, alpha: 0.16)
        glow.strokeColor = .clear
        glow.blendMode = .add
        glow.position = CGPoint(x: 0, y: 10)
        glow.zPosition = -0.02
        glow.run(.repeatForever(.sequence([.scale(to: 1.1, duration: 0.5), .scale(to: 0.94, duration: 0.5)])))
        campfire.addChild(glow)
        world.addChild(campfire)

        let stall = SKSpriteNode(texture: Art.texture("stall"))
        stall.anchorPoint = CGPoint(x: 0.5, y: 2.5 / 46)
        stall.position = shopPosition
        stall.zPosition = depth(shopPosition.y)
        world.addChild(stall)
        // The merchant stands beside the stall, in front of it, so the awning never hides them.
        // Drawn with the hero's own skeleton, so it shares the hero's frame size and ground line.
        let merchantFrames = Art.frames("merchant", frameWidth: CGFloat(HeroArt.frameWidth), frameHeight: CGFloat(HeroArt.frameHeight))
        let merchant = SKSpriteNode(texture: merchantFrames.first)
        merchant.anchorPoint = CGPoint(x: 0.5, y: CGFloat(HeroArt.footRow) / CGFloat(HeroArt.frameHeight))
        merchant.position = CGPoint(x: shopPosition.x + 34, y: shopPosition.y - 6)
        merchant.zPosition = depth(merchant.position.y)
        merchant.run(.repeatForever(.animate(with: merchantFrames, timePerFrame: 0.3)))
        world.addChild(merchant)

        let forge = SKSpriteNode(texture: Art.frames("forge", frameWidth: 50, frameHeight: 44)[0])
        forge.anchorPoint = CGPoint(x: 0.5, y: 2.5 / 44)
        forge.position = forgePosition
        forge.zPosition = depth(forgePosition.y)
        forge.run(.repeatForever(.animate(with: Art.frames("forge", frameWidth: 50, frameHeight: 44), timePerFrame: 0.18)))
        world.addChild(forge)

        let shadow = SKSpriteNode(texture: Art.texture("shadow"))
        shadow.position = CGPoint(x: 0, y: 1)
        shadow.setScale(1.2)
        hero.addChild(shadow)
        for node in [toolBack, heroBody, toolFront] {
            node.anchorPoint = CGPoint(x: 0.5, y: CGFloat(HeroArt.footRow) / CGFloat(HeroArt.frameHeight))
            node.size = GameScene.heroSize
        }
        toolBack.zPosition = -0.01
        toolFront.zPosition = 0.01
        toolBack.isHidden = true
        toolFront.isHidden = true
        heroBody.addChild(toolBack)
        heroBody.addChild(toolFront)
        hero.addChild(heroBody)
        hero.position = isWalkable(state.heroPosition) ? state.heroPosition : spawnPoint
        world.addChild(hero)

        for node in [joystickRing, joystickKnob] {
            node.zPosition = 950
            node.alpha = 0
            cameraNode.addChild(node)
        }
        joystickRing.strokeColor = UIColor(white: 1, alpha: 0.55)
        joystickRing.lineWidth = 1.5
        joystickRing.fillColor = UIColor(white: 1, alpha: 0.12)
        joystickKnob.strokeColor = .clear
        joystickKnob.fillColor = UIColor(white: 1, alpha: 0.6)

        for tile in unlocked.sorted() { populate(tile: tile, animated: false) }
        state.onUnlock = { [weak self] tile in self?.unlock(tile) }
        state.onLevelUp = { [weak self] in self?.celebrateLevelUp() }
        state.onDebug = { [weak self] action in self?.debug(action) }
        layout()
        cameraNode.position = hero.position
        heroBody.texture = heroFrames[0][0]
        SoundBank.shared.playMusic(for: biome(at: hero.position), fade: 1.5)
    }

    override func didChangeSize(_ oldSize: CGSize) {
        guard isSetUp else { return }
        layout()
        // A turn of the device can swallow the end of a drag: drop it and recentre on the hero.
        releaseJoystick()
        cameraNode.position = CGPoint(x: hero.position.x, y: hero.position.y + 12)
    }

    private func releaseJoystick() {
        joystickTouch = nil
        moveInput = .zero
        for node in [joystickRing, joystickKnob] {
            node.removeAllActions()
            node.alpha = 0
        }
    }

    private func layout() {
        // Whole device pixels per art pixel keep the pixel art crisp; about 600 art pixels fit along the long side.
        let screenScale = view?.contentScaleFactor ?? UIScreen.main.scale
        let pixelsPerArtPixel = max(1, (max(size.width, size.height) * screenScale / 600).rounded())
        cameraNode.setScale(screenScale / pixelsPerArtPixel)
    }

    private func depth(_ y: CGFloat) -> CGFloat { 100 - y * 0.05 }

    private static func direction(of vector: CGVector) -> Int {
        (Int((atan2(vector.dx, -vector.dy) / (.pi / 4)).rounded()) + 8) % 8
    }

    // MARK: - Loop

    override func update(_ currentTime: TimeInterval) {
        let dt = lastUpdate == 0 ? 0 : CGFloat(min(currentTime - lastUpdate, 1.0 / 30))
        lastUpdate = currentTime
        // A tiny freeze when a blow lands makes hits feel heavy.
        if hitStop > 0 {
            hitStop -= dt
            updateCamera(dt)
            return
        }
        if !isDown {
            updateHero(dt)
            updateAction(dt)
            updateCampfire(dt)
        }
        updateEnemies(dt)
        updateDrops(dt)
        updateOrbs(dt)
        updateRegrowth(dt)
        updateWaves(dt)
        updateCamera(dt)
        updateMusic(dt)
        offerTimer -= dt
        if offerTimer <= 0 {
            offerTimer = 0.15
            updateOffer()
        }
    }

    // MARK: - Walking

    private func isLand(_ point: CGPoint) -> Bool {
        let p = LandRenderer.pixel(of: point)
        guard p.x >= 0, p.y >= 0, p.x < LandRenderer.width, p.y < LandRenderer.height, !landMask.isEmpty else { return false }
        return landMask[p.y * LandRenderer.width + p.x]
    }

    /// The music follows the ground under the hero, once it has stayed the same for a moment.
    private func updateMusic(_ dt: CGFloat) {
        musicTimer -= dt
        guard musicTimer <= 0 else { return }
        musicTimer = 0.4
        let here = biome(at: hero.position)
        if here != musicCandidate {
            musicCandidate = here
            musicCandidateTime = 0
        } else {
            musicCandidateTime += 0.4
            if musicCandidateTime >= 1.2 { SoundBank.shared.playMusic(for: here) }
        }
    }

    private func biome(at point: CGPoint) -> Biome {
        let p = LandRenderer.pixel(of: point)
        guard p.x >= 0, p.y >= 0, p.x < LandRenderer.width, p.y < LandRenderer.height, !biomeMap.isEmpty else { return .meadow }
        return Biome(rawValue: Int(biomeMap[p.y * LandRenderer.width + p.x])) ?? .meadow
    }

    /// Shows a freshly built coast; when new land rises it fades in over the old one.
    private func apply(_ result: LandRenderer.Result, animated: Bool) {
        landMask = result.land
        biomeMap = result.biome
        let texture = SKTexture(cgImage: result.image)
        texture.filteringMode = .nearest
        let sprite = SKSpriteNode(texture: texture)
        sprite.anchorPoint = CGPoint(x: 0, y: 1)
        sprite.position = CGPoint(x: -CGFloat(LandRenderer.width) / 2, y: CGFloat(LandRenderer.height) / 2)
        sprite.zPosition = 2
        world.addChild(sprite)
        let old = landSprite
        landSprite = sprite
        if animated {
            sprite.alpha = 0
            sprite.run(.fadeIn(withDuration: 0.7))
            old.run(.sequence([.wait(forDuration: 0.7), .removeFromParent()]))
        } else {
            old.removeFromParent()
        }
        state.mapImage = UIImage(cgImage: result.image)
        state.unlockedTiles = unlocked
    }

    /// The hero's feet need a little room on every side, but joined tiles have no border between them.
    private func isWalkable(_ point: CGPoint) -> Bool {
        isLand(point)
            && isLand(CGPoint(x: point.x + 6, y: point.y))
            && isLand(CGPoint(x: point.x - 6, y: point.y))
            && isLand(CGPoint(x: point.x, y: point.y + 4))
            && isLand(CGPoint(x: point.x, y: point.y - 5))
    }

    private func updateHero(_ dt: CGFloat) {
        // Ease toward the joystick so starts and stops feel soft.
        let speed = baseSpeed * (state.fastWalk ? 2.2 : 1)
        let target = CGVector(dx: moveInput.dx * speed, dy: moveInput.dy * speed)
        let blend = min(1, dt * 12)
        velocity.dx += (target.dx - velocity.dx) * blend
        velocity.dy += (target.dy - velocity.dy) * blend
        let start = hero.position
        var next = CGPoint(x: start.x + velocity.dx * dt, y: start.y + velocity.dy * dt)
        if !isWalkable(next) {
            // Slide along coasts instead of stopping dead.
            let alongX = CGPoint(x: next.x, y: start.y)
            let alongY = CGPoint(x: start.x, y: next.y)
            if isWalkable(alongX) { next = alongX } else if isWalkable(alongY) { next = alongY } else { next = start }
        }
        let obstacles = resources.filter { $0.kind.radius > 0 }.map { ($0.node.position, $0.kind.radius) } + landmarks.map { ($0.point, $0.radius) }
        for (center, radius) in obstacles {
            let dx = next.x - center.x
            let dy = (next.y - center.y) * 1.6
            let distance = hypot(dx, dy)
            let minimum = radius + 4
            if distance < minimum && distance > 0.01 {
                let pushed = CGPoint(x: center.x + dx / distance * minimum, y: center.y + dy / distance * minimum / 1.6)
                if isWalkable(pushed) { next = pushed }
            }
        }
        hero.position = next
        let moved = hypot(next.x - start.x, next.y - start.y)
        walkDistance += moved
        dustDistance += moved
        if dustDistance > 14 {
            dustDistance = 0
            puff(at: CGPoint(x: hero.position.x, y: hero.position.y + 1))
        }

        // Face where we walk, unless a swing just turned us toward a target.
        if actionCooldown <= 0.1, hypot(velocity.dx, velocity.dy) > 8 {
            facing = GameScene.direction(of: velocity)
        }
        if attackClock < GameScene.attackLength {
            attackClock += dt
            let frame = GameScene.attackTimes.lastIndex { $0 <= attackClock } ?? 0
            let row = attackFrames[facing]
            heroBody.texture = row[min(row.count - 1, frame)]
            let toolColumn = attackColumn + frame
            let back = toolBackFrames[facing]
            let front = toolFrontFrames[facing]
            toolBack.texture = toolColumn < back.count ? back[toolColumn] : nil
            toolFront.texture = toolColumn < front.count ? front[toolColumn] : nil
            toolBack.isHidden = false
            toolFront.isHidden = false
        } else {
            toolBack.isHidden = true
            toolFront.isHidden = true
            if moved > 0.15 {
                // Twelve frames over one full stride (two steps).
                heroBody.texture = heroFrames[facing][HeroArt.idleFrames + Int(walkDistance / 1.8) % 12]
                idleClock = 0
            } else {
                idleClock += dt
                heroBody.texture = heroFrames[facing][Int(idleClock * 5) % HeroArt.idleFrames]
            }
        }
        hero.zPosition = depth(hero.position.y)

        publishTimer += dt
        if publishTimer > 0.1 {
            publishTimer = 0
            state.heroPosition = hero.position
            let tile = World.tile(at: hero.position)
            if state.currentTile != tile { state.currentTile = tile }
        }

        if invulnerable > 0 {
            invulnerable -= dt
            heroBody.alpha = Int(invulnerable * 14) % 2 == 0 ? 0.35 : 1
        } else {
            heroBody.alpha = 1
        }
    }

    private func updateCampfire(_ dt: CGFloat) {
        let distance = hypot(hero.position.x - campfirePosition.x, hero.position.y - campfirePosition.y)
        guard distance < 38, state.health < state.maxHealth else {
            healTimer = 0
            return
        }
        healTimer += dt
        if healTimer > 0.6 {
            healTimer = 0
            let amount = max(1, state.maxHealth / 10)
            state.health = min(state.maxHealth, state.health + amount)
            SoundBank.shared.play(.heal, volume: 0.6, pitchJitter: 0)
            popText("+\(amount)", at: CGPoint(x: hero.position.x, y: hero.position.y + 34), color: UIColor(red: 0.5, green: 1, blue: 0.5, alpha: 1))
        }
    }

    // MARK: - Automatic gathering and fighting

    private func updateAction(_ dt: CGFloat) {
        actionCooldown -= dt
        hintTimer -= dt
        guard actionCooldown <= 0 else { return }
        let origin = hero.position

        // Enemies come first; every enemy within reach takes the same blow.
        let reachable = enemies.filter { $0.health > 0 && hypot($0.node.position.x - origin.x, ($0.node.position.y - origin.y) * 1.2) < 28 }
        if let nearest = reachable.min(by: { distance(to: $0.node.position) < distance(to: $1.node.position) }) {
            swing(toward: nearest.node.position, with: .sword) { [weak self] in
                guard let self = self else { return }
                for enemy in reachable where enemy.health > 0 { self.hit(enemy) }
            }
            return
        }

        // Otherwise hit every rock or plant in reach that the nearest one's tool works on.
        // Veins that need a better pickaxe are left alone, with a hint now and then.
        let inReach = resources.filter { $0.health > 0 && reach(to: $0) < $0.kind.radius + 15 }
        let pickaxe = state.level(of: .pickaxe)
        let workable = inReach.filter { $0.kind.requiredLevel <= pickaxe }
        if hintTimer <= 0, workable.isEmpty, let tough = inReach.first(where: { $0.kind.requiredLevel > pickaxe }) {
            hintTimer = 2.5
            if case .ore(let ore) = tough.kind {
                state.show("\(ore.item.title) needs a level \(ore.pickaxeLevel) pickaxe")
            }
            SoundBank.shared.play(.deny, volume: 0.5)
        }
        guard let nearest = workable.min(by: { reach(to: $0) < reach(to: $1) }) else { return }
        let tool = nearest.kind.tool
        let targets = workable.filter { $0.kind.tool == tool }
        swing(toward: nearest.node.position, with: tool) { [weak self] in
            guard let self = self else { return }
            for resource in targets where resource.health > 0 { self.hit(resource) }
        }
    }

    private func distance(to point: CGPoint) -> CGFloat {
        hypot(point.x - hero.position.x, point.y - hero.position.y)
    }

    private func reach(to resource: Resource) -> CGFloat {
        hypot(resource.node.position.x - hero.position.x, (resource.node.position.y - hero.position.y) * 1.3)
    }

    /// Turns the hero toward the target, in any of eight directions, and plays the swing of the right
    /// tool (pickaxe for rocks, axe for plants, sword for enemies); the blow lands where the hero faces.
    private func swing(toward point: CGPoint, with tool: Tool, impact: @escaping () -> Void) {
        actionCooldown = 0.38
        let aim = CGVector(dx: point.x - hero.position.x, dy: point.y - hero.position.y)
        if hypot(aim.dx, aim.dy) > 0.5 { facing = GameScene.direction(of: aim) }
        let level = min(max(state.level(of: tool), 1), Tool.maxLevel)
        attackColumn = (tool.index * Tool.maxLevel + level - 1) * GameScene.attackFrameCount
        attackClock = 0
        SoundBank.shared.play(.swing, volume: 0.6)
        let impactTime = TimeInterval(GameScene.attackTimes[GameScene.impactFrame])
        run(.sequence([.wait(forDuration: impactTime), .run { [weak self] in
            guard let self = self else { return }
            if tool == .sword { self.slash() }
            // A little squash on the hero as the blow lands.
            self.heroBody.run(.sequence([
                .group([.scaleX(to: 1.08, duration: 0.04), .scaleY(to: 0.93, duration: 0.04)]),
                .group([.scaleX(to: 1, duration: 0.08), .scaleY(to: 1, duration: 0.08)]),
            ]))
            impact()
        }]))
    }

    /// A bright crescent beam that sweeps in front of the hero when the sword strikes.
    private func slash() {
        let frames = slashFrames[facing]
        guard !frames.isEmpty else { return }
        let node = SKSpriteNode(texture: frames[0])
        node.size = CGSize(width: 96, height: 96)
        node.position = CGPoint(x: hero.position.x, y: hero.position.y + 20)
        node.zPosition = hero.zPosition + 0.5
        node.blendMode = .add
        world.addChild(node)
        node.run(.sequence([
            .animate(with: frames, timePerFrame: 0.04),
            .fadeOut(withDuration: 0.1),
            .removeFromParent(),
        ]))
    }

    /// A small bar over whatever was hit, showing how much is left; it fades when left alone.
    private func showHealthBar(on node: SKNode, height: CGFloat, fraction: CGFloat) {
        let width: CGFloat = 18
        let bar: SKNode
        if let existing = node.childNode(withName: "health") {
            bar = existing
        } else {
            bar = SKNode()
            bar.name = "health"
            bar.zPosition = 50
            let back = SKSpriteNode(color: UIColor(red: 0.2, green: 0.12, blue: 0.25, alpha: 0.85), size: CGSize(width: width + 2, height: 4))
            back.anchorPoint = CGPoint(x: 0, y: 0.5)
            back.position = CGPoint(x: -width / 2 - 1, y: 0)
            bar.addChild(back)
            let fill = SKSpriteNode(color: .green, size: CGSize(width: width, height: 2))
            fill.name = "fill"
            fill.anchorPoint = CGPoint(x: 0, y: 0.5)
            fill.position = CGPoint(x: -width / 2, y: 0)
            bar.addChild(fill)
            node.addChild(bar)
        }
        bar.position = CGPoint(x: 0, y: height + 5)
        bar.removeAllActions()
        bar.alpha = 1
        if let fill = bar.childNode(withName: "fill") as? SKSpriteNode {
            let f = max(0, min(1, fraction))
            fill.size = CGSize(width: max(1, (width * f).rounded()), height: 2)
            fill.color = f > 0.6 ? UIColor(red: 0.45, green: 0.86, blue: 0.4, alpha: 1)
                : (f > 0.3 ? UIColor(red: 1, green: 0.8, blue: 0.3, alpha: 1) : UIColor(red: 1, green: 0.38, blue: 0.38, alpha: 1))
        }
        bar.run(.sequence([.wait(forDuration: 1.6), .fadeOut(withDuration: 0.3)]))
    }

    private func hit(_ resource: Resource) {
        // Each forge upgrade makes the tool hit harder.
        let damage = state.level(of: resource.kind.tool)
        resource.health -= damage
        let node = resource.node
        SoundBank.shared.play(resource.kind.tool == .pickaxe ? .mine : .chop)
        tapHaptic.impactOccurred(intensity: 0.5)
        node.removeAction(forKey: "hit")
        node.xScale = 1
        node.yScale = 1
        node.run(.sequence([
            .group([.scaleX(to: 1.16, duration: 0.05), .scaleY(to: 0.86, duration: 0.05)]),
            .group([.scaleX(to: 0.93, duration: 0.06), .scaleY(to: 1.08, duration: 0.06)]),
            .group([.scaleX(to: 1, duration: 0.06), .scaleY(to: 1, duration: 0.06)]),
        ]), withKey: "hit")
        flashWhite(node)
        let top = CGPoint(x: node.position.x, y: node.position.y + node.size.height * 0.45)
        burst(at: top, color: resource.kind.particleColor, count: 5)
        showHealthBar(on: node, height: node.size.height - 2, fraction: CGFloat(resource.health) / CGFloat(resource.kind.health))
        addShake(0.06, strength: 1)
        guard resource.health <= 0 else { return }

        SoundBank.shared.play(.shatter, volume: 0.8)
        burst(at: top, color: resource.kind.particleColor, count: 14)
        addShake(0.12, strength: 1.5)
        resources.removeAll { $0 === resource }
        node.run(.sequence([.group([.scale(to: 0.2, duration: 0.14), .fadeOut(withDuration: 0.14)]), .removeFromParent()]))
        spawnDrops(resource.kind.drops, at: node.position)
    }

    private func hit(_ enemy: Enemy) {
        let sword = CGFloat(state.level(of: .sword))
        let critical = CGFloat.random(in: 0...1) < 0.12
        let damage = (sword + Progress.damageBonus(state.level)) * (critical ? 2 : 1)
        enemy.health -= damage
        SoundBank.shared.play(.squish)
        tapHaptic.impactOccurred(intensity: critical ? 1 : 0.7)
        hitStop = critical ? 0.08 : 0.045
        addShake(critical ? 0.18 : 0.1, strength: critical ? 2.5 : 1.5)
        let dx = enemy.node.position.x - hero.position.x
        let dy = enemy.node.position.y - hero.position.y
        let length = max(1, hypot(dx, dy))
        let push: CGFloat = enemy.kind == .golem ? 60 : 140
        enemy.knockback = CGVector(dx: dx / length * push, dy: dy / length * push)
        flashWhite(enemy.body)
        enemy.body.run(.sequence([
            .group([.scaleX(to: 1.25 * (enemy.body.xScale < 0 ? -1 : 1), duration: 0.05), .scaleY(to: 0.8, duration: 0.05)]),
            .group([.scaleX(to: enemy.body.xScale < 0 ? -1 : 1, duration: 0.08), .scaleY(to: 1, duration: 0.08)]),
        ]))
        let center = CGPoint(x: enemy.node.position.x, y: enemy.node.position.y + enemy.kind.frameSize.height * 0.4)
        burst(at: center, color: enemy.kind.color, count: 5)
        popText(GameScene.format(damage), at: CGPoint(x: center.x, y: center.y + 10),
                color: critical ? UIColor(red: 1, green: 0.85, blue: 0.2, alpha: 1) : .white, big: critical)
        showHealthBar(on: enemy.node, height: enemy.kind.frameSize.height - 6, fraction: enemy.health / enemy.maxHealth)
        guard enemy.health <= 0 else { return }

        SoundBank.shared.play(.poof)
        burst(at: center, color: enemy.kind.color, count: 18)
        ring(at: center, color: .white)
        addShake(0.2, strength: 2.5)
        enemies.removeAll { $0 === enemy }
        enemy.label.removeFromParent()
        enemy.node.run(.sequence([.group([.scaleX(to: 1.6, duration: 0.12), .scaleY(to: 0.3, duration: 0.12), .fadeOut(withDuration: 0.12)]), .removeFromParent()]))
        spawnDrops(enemy.kind.drops, at: enemy.node.position)
        spawnOrbs(Progress.enemyExperience(level: enemy.level), at: center)
    }

    private static func format(_ value: CGFloat) -> String {
        abs(value - value.rounded()) < 0.05 ? String(Int(value.rounded())) : String(format: "%.1f", value)
    }

    // MARK: - Juice

    private func addShake(_ duration: CGFloat, strength: CGFloat) {
        shake = max(shake, duration)
        shakeStrength = max(strength, shake > 0 ? shakeStrength : 0)
    }

    private func flashWhite(_ sprite: SKSpriteNode) {
        sprite.removeAction(forKey: "flash")
        sprite.color = .white
        sprite.colorBlendFactor = 0.9
        sprite.run(.sequence([.wait(forDuration: 0.06), .colorize(withColorBlendFactor: 0, duration: 0.12)]), withKey: "flash")
    }

    /// A number or word that pops up, bounces and floats away.
    private func popText(_ text: String, at point: CGPoint, color: UIColor, big: Bool = false) {
        let label = GameScene.pixelLabel(text, size: big ? 12 : 8, color: color)
        let shadow = GameScene.pixelLabel(text, size: big ? 12 : 8, color: UIColor(white: 0, alpha: 0.55))
        shadow.position = CGPoint(x: 1 * 4, y: -1 * 4)
        shadow.zPosition = -0.01
        shadow.setScale(1)
        label.addChild(shadow)
        label.position = CGPoint(x: point.x + .random(in: -4...4), y: point.y)
        label.zPosition = 400
        world.addChild(label)
        label.setScale(0.1)
        label.run(.sequence([
            .group([.scale(to: big ? 0.36 : 0.3, duration: 0.08), .moveBy(x: 0, y: 6, duration: 0.08)]),
            .scale(to: 0.25, duration: 0.08),
            .group([.moveBy(x: .random(in: -6...6), y: 14, duration: 0.6), .sequence([.wait(forDuration: 0.35), .fadeOut(withDuration: 0.25)])]),
            .removeFromParent(),
        ]))
    }

    private func puff(at point: CGPoint) {
        for _ in 0..<2 {
            let dust = SKSpriteNode(color: UIColor(white: 1, alpha: 0.6), size: CGSize(width: 2, height: 2))
            dust.position = CGPoint(x: point.x + .random(in: -4...4), y: point.y)
            dust.zPosition = hero.zPosition - 0.1
            world.addChild(dust)
            dust.run(.sequence([
                .group([.moveBy(x: .random(in: -4...4), y: .random(in: 2...5), duration: 0.35), .fadeOut(withDuration: 0.35)]),
                .removeFromParent(),
            ]))
        }
    }

    private func ring(at point: CGPoint, color: UIColor) {
        let circle = SKShapeNode(circleOfRadius: 6)
        circle.strokeColor = color
        circle.lineWidth = 2
        circle.fillColor = .clear
        circle.position = point
        circle.zPosition = 330
        world.addChild(circle)
        circle.run(.sequence([.group([.scale(to: 3, duration: 0.25), .fadeOut(withDuration: 0.25)]), .removeFromParent()]))
    }

    private func celebrateLevelUp() {
        SoundBank.shared.play(.unlock, pitchJitter: 0)
        hurtHaptic.impactOccurred()
        let center = CGPoint(x: hero.position.x, y: hero.position.y + 20)
        for i in 0..<3 {
            run(.sequence([.wait(forDuration: Double(i) * 0.12), .run { [weak self] in
                self?.ring(at: center, color: UIColor(red: 1, green: 0.86, blue: 0.3, alpha: 1))
            }]))
        }
        burst(at: center, color: UIColor(red: 1, green: 0.86, blue: 0.3, alpha: 1), count: 24)
        popText("LEVEL UP!", at: CGPoint(x: center.x, y: center.y + 20), color: UIColor(red: 1, green: 0.9, blue: 0.35, alpha: 1), big: true)
        let pillar = SKSpriteNode(color: UIColor(red: 1, green: 0.95, blue: 0.6, alpha: 0.5), size: CGSize(width: 20, height: 80))
        pillar.anchorPoint = CGPoint(x: 0.5, y: 0)
        pillar.blendMode = .add
        pillar.position = hero.position
        pillar.zPosition = hero.zPosition + 1
        world.addChild(pillar)
        pillar.run(.sequence([.group([.scaleX(to: 0.1, duration: 0.6), .fadeOut(withDuration: 0.6)]), .removeFromParent()]))
        refreshEnemyLabels()
        state.onSave?()
    }

    // MARK: - Drops and experience

    private func spawnDrops(_ table: [Drop], at origin: CGPoint) {
        for drop in table where CGFloat.random(in: 0...1) <= drop.chance {
            for _ in 0..<Int.random(in: drop.amount) {
                let item = DropNode(item: drop.item)
                item.node.position = origin
                item.node.zPosition = depth(origin.y) + 0.5
                let shadow = SKSpriteNode(texture: Art.texture("shadow"))
                shadow.setScale(0.55)
                item.node.addChild(shadow)
                item.icon.anchorPoint = CGPoint(x: 0.5, y: 0.1)
                item.node.addChild(item.icon)
                world.addChild(item.node)
                drops.append(item)

                let angle = CGFloat.random(in: 0...(2 * .pi))
                let distance = CGFloat.random(in: 9...18)
                var landing = CGPoint(x: origin.x + cos(angle) * distance, y: origin.y + sin(angle) * distance * 0.7)
                if !isWalkable(landing) { landing = origin }
                item.node.run(.move(to: landing, duration: 0.4))
                item.icon.run(.sequence([
                    .moveBy(x: 0, y: 16, duration: 0.2),
                    .moveBy(x: 0, y: -16, duration: 0.2),
                    .moveBy(x: 0, y: 4, duration: 0.08),
                    .moveBy(x: 0, y: -4, duration: 0.08),
                    .repeatForever(.sequence([.moveBy(x: 0, y: 2, duration: 0.5), .moveBy(x: 0, y: -2, duration: 0.5)])),
                ]))
            }
        }
    }

    private func updateDrops(_ dt: CGFloat) {
        let target = CGPoint(x: hero.position.x, y: hero.position.y + 8)
        var collected: [DropNode] = []
        for drop in drops {
            drop.age += dt
            let dx = target.x - drop.node.position.x
            let dy = target.y - drop.node.position.y
            let distance = hypot(dx, dy)
            if !drop.flying, !isDown, drop.age > 0.55, distance < 44 {
                drop.flying = true
                drop.node.removeAllActions()
                drop.icon.removeAllActions()
                drop.icon.position = .zero
            }
            guard drop.flying else { continue }
            drop.flySpeed += 420 * dt
            let step = min(distance, drop.flySpeed * dt)
            if distance < 4 {
                collected.append(drop)
            } else {
                drop.node.position = CGPoint(x: drop.node.position.x + dx / distance * step, y: drop.node.position.y + dy / distance * step)
                drop.node.zPosition = 300
            }
        }
        for drop in collected {
            drops.removeAll { $0 === drop }
            drop.node.removeFromParent()
            state.add(drop.item)
            state.notePickup(drop.item, 1)
            SoundBank.shared.play(drop.item == .coin ? .coin : .pickup, volume: 0.7)
            heroBody.run(.sequence([.scaleY(to: 1.05, duration: 0.04), .scaleY(to: 1, duration: 0.06)]))
        }
    }

    private func spawnOrbs(_ experience: Int, at origin: CGPoint) {
        let count = min(6, max(2, experience / 3))
        let share = max(1, experience / count)
        var left = experience
        for k in 0..<count {
            let value = k == count - 1 ? left : share
            left -= value
            let node = SKSpriteNode(color: UIColor(red: 0.55, green: 0.9, blue: 1, alpha: 1), size: CGSize(width: 3, height: 3))
            node.blendMode = .add
            node.position = origin
            node.zPosition = 320
            let glow = SKSpriteNode(color: UIColor(red: 0.3, green: 0.7, blue: 1, alpha: 0.4), size: CGSize(width: 6, height: 6))
            glow.zPosition = -0.01
            node.addChild(glow)
            world.addChild(node)
            let angle = CGFloat.random(in: 0...(2 * .pi))
            node.run(.moveBy(x: cos(angle) * 14, y: sin(angle) * 10 + 8, duration: 0.3))
            orbs.append(Orb(node: node, value: value))
        }
    }

    private func updateOrbs(_ dt: CGFloat) {
        let target = CGPoint(x: hero.position.x, y: hero.position.y + 14)
        var collected: [Orb] = []
        for orb in orbs {
            orb.age += dt
            guard orb.age > 0.35 else { continue }
            orb.speed += 520 * dt
            let dx = target.x - orb.node.position.x
            let dy = target.y - orb.node.position.y
            let distance = hypot(dx, dy)
            if distance < 5 {
                collected.append(orb)
            } else {
                let step = min(distance, orb.speed * dt)
                orb.node.position = CGPoint(x: orb.node.position.x + dx / distance * step, y: orb.node.position.y + dy / distance * step)
            }
        }
        for orb in collected {
            orbs.removeAll { $0 === orb }
            orb.node.removeFromParent()
            SoundBank.shared.play(.pickup, volume: 0.35, pitchJitter: 0.2)
            state.gainExperience(orb.value)
        }
    }

    // MARK: - Populating land

    private func populate(tile: Int, animated: Bool) {
        for i in 0..<World.resourceCap {
            if animated {
                run(.sequence([.wait(forDuration: 0.3 + Double(i) * 0.04), .run { [weak self] in self?.spawnResource(on: tile, animated: true) }]))
            } else {
                spawnResource(on: tile, animated: false)
            }
        }
        for _ in 0..<World.tiles[tile].slimeCount { spawnEnemy(on: tile) }
    }

    /// A random spot on the tile's land with at least `room` of ground around it, away from water.
    private func randomPoint(on tile: Int, room: CGFloat) -> CGPoint? {
        let c = World.center(of: tile)
        for _ in 0..<40 {
            let p = CGPoint(x: c.x + .random(in: -World.apothem...World.apothem), y: c.y + .random(in: -World.radius...World.radius))
            if World.isInside(p, tile: tile, inset: 4), hasRoom(p, room) { return p }
        }
        return nil
    }

    private func hasRoom(_ p: CGPoint, _ room: CGFloat) -> Bool {
        isLand(p) && isLand(CGPoint(x: p.x + room, y: p.y)) && isLand(CGPoint(x: p.x - room, y: p.y))
            && isLand(CGPoint(x: p.x, y: p.y + room)) && isLand(CGPoint(x: p.x, y: p.y - room))
    }

    private func isClear(_ p: CGPoint, spacing: CGFloat) -> Bool {
        resources.allSatisfy { hypot($0.node.position.x - p.x, $0.node.position.y - p.y) > spacing }
            && hypot(hero.position.x - p.x, hero.position.y - p.y) > 28
            && landmarks.allSatisfy { hypot($0.point.x - p.x, $0.point.y - p.y) > $0.clearance }
            && hypot(spawnPoint.x - p.x, spawnPoint.y - p.y) > 30
    }

    /// Grows one resource, or a little group of the same kind: a copse of trees or a pile of rocks.
    private func spawnResource(on tile: Int, animated: Bool) {
        let count = resources.filter({ $0.tile == tile }).count
        guard count < World.resourceCap else { return }
        var spot: CGPoint?
        for _ in 0..<30 {
            if let p = randomPoint(on: tile, room: 10), isClear(p, spacing: 28) { spot = p; break }
        }
        guard let position = spot else { return }

        // The ground under the spot decides what grows there, so borders mix both biomes.
        let ground = biome(at: position)
        let table = ground.resources
        let total = table.reduce(0) { $0 + $1.weight } + ground.oreWeight
        var roll = Int.random(in: 0..<total)
        var kind = table[0].kind
        var picked = false
        for entry in table {
            if roll < entry.weight { kind = entry.kind; picked = true; break }
            roll -= entry.weight
        }
        if !picked { kind = oreVein(at: position, on: ground) ?? kind }

        var spots = [position]
        let groups = kind.radius >= 5 && Int.random(in: 0..<10) < 6
        if groups {
            let extra = Int.random(in: 1...3)
            for _ in 0..<(extra * 4) where spots.count <= extra && count + spots.count < World.resourceCap {
                let angle = CGFloat.random(in: 0...(2 * .pi))
                let gap = CGFloat.random(in: 16...22)
                let p = CGPoint(x: position.x + cos(angle) * gap, y: position.y + sin(angle) * gap * 0.75)
                let apart = spots.allSatisfy { hypot($0.x - p.x, $0.y - p.y) > 14 }
                if apart, World.isInside(p, tile: tile, inset: 4), hasRoom(p, 8), isClear(p, spacing: 14) { spots.append(p) }
            }
        }
        for (index, p) in spots.enumerated() {
            // Small rocks gather around a big one, and the other way around.
            var member = kind
            if index > 0, let partner = kind.rockPartner, Bool.random() { member = partner }
            addResource(member, on: tile, at: p, animated: animated)
        }
    }

    /// Picks which ore a vein holds: rarer ores need the right biome and more distance from home.
    private func oreVein(at point: CGPoint, on ground: Biome) -> ResourceKind? {
        let distance = World.distanceFromHome(point)
        let weights = Ore.allCases.map { ($0, $0.weight(on: ground, distance: distance)) }
        let total = weights.reduce(0) { $0 + $1.1 }
        guard total > 0 else { return nil }
        var roll = Double.random(in: 0..<total)
        for (ore, weight) in weights {
            if roll < weight { return .ore(ore) }
            roll -= weight
        }
        return .ore(.coal)
    }

    private func addResource(_ kind: ResourceKind, on tile: Int, at position: CGPoint, animated: Bool) {
        let texture = Art.texture(kind.textureName)
        let node = SKSpriteNode(texture: texture)
        node.anchorPoint = CGPoint(x: 0.5, y: 2.5 / texture.size().height)
        node.position = position
        node.zPosition = depth(position.y)
        let shadow = SKSpriteNode(texture: Art.texture("shadow"))
        shadow.position = CGPoint(x: 0, y: 1)
        shadow.zPosition = -0.01
        shadow.setScale(texture.size().width / 20)
        node.addChild(shadow)
        world.addChild(node)
        resources.append(Resource(kind: kind, tile: tile, node: node))
        if animated {
            node.setScale(0)
            node.run(.sequence([.scale(to: 1.15, duration: 0.12), .scale(to: 1, duration: 0.08)]))
        }
    }

    // MARK: - Enemies

    private func spawnEnemy(on tile: Int, near point: CGPoint? = nil) {
        var found: CGPoint?
        for _ in 0..<20 {
            if let point = point {
                let p = CGPoint(x: point.x + .random(in: -70...70), y: point.y + .random(in: -50...50))
                if World.isInside(p, tile: tile, inset: 14), hasRoom(p, 14), hypot(p.x - hero.position.x, p.y - hero.position.y) > 40 {
                    found = p
                    break
                }
                continue
            }
            guard let p = randomPoint(on: tile, room: 14) else { continue }
            if hypot(p.x - hero.position.x, p.y - hero.position.y) > 90, hypot(p.x - campfirePosition.x, p.y - campfirePosition.y) > 110 {
                found = p
                break
            }
        }
        guard let position = found else { return }
        let land = World.tiles[tile]
        let table = biome(at: position).enemies
        let total = table.reduce(0) { $0 + $1.weight }
        var roll = Int.random(in: 0..<max(1, total))
        var kind = table.first?.kind ?? .slime
        for entry in table {
            if roll < entry.weight { kind = entry.kind; break }
            roll -= entry.weight
        }
        let enemy = Enemy(kind: kind, level: Int.random(in: land.enemyLevel), tile: tile)
        enemy.node.position = position
        enemy.body.anchorPoint = CGPoint(x: 0.5, y: max(0, kind.footOffset) / kind.frameSize.height)
        enemy.body.size = kind.frameSize
        enemy.body.texture = enemy.frames.first
        if kind == .bat { enemy.body.position = CGPoint(x: 0, y: 10) }
        let shadow = SKSpriteNode(texture: Art.texture("shadow"))
        shadow.position = CGPoint(x: 0, y: 1)
        shadow.zPosition = -0.01
        shadow.setScale(kind.frameSize.width / 22)
        enemy.node.addChild(shadow)
        enemy.node.addChild(enemy.body)
        enemy.label.position = CGPoint(x: 0, y: kind.frameSize.height - 4 + (kind == .bat ? 14 : 4))
        enemy.label.zPosition = 60
        enemy.node.addChild(enemy.label)
        colorLabel(of: enemy)
        enemy.node.setScale(0)
        enemy.node.run(.sequence([.wait(forDuration: 0.3), .scale(to: 1, duration: 0.2)]))
        world.addChild(enemy.node)
        enemies.append(enemy)
    }

    /// The level tag above an enemy is green when it is weaker than the hero, yellow when close and red when stronger.
    private func colorLabel(of enemy: Enemy) {
        let gap = enemy.level - state.level
        if gap <= -1 {
            enemy.label.fontColor = UIColor(red: 0.55, green: 1, blue: 0.5, alpha: 1)
        } else if gap <= 1 {
            enemy.label.fontColor = UIColor(red: 1, green: 0.92, blue: 0.45, alpha: 1)
        } else {
            enemy.label.fontColor = UIColor(red: 1, green: 0.42, blue: 0.4, alpha: 1)
        }
    }

    private func refreshEnemyLabels() {
        for enemy in enemies { colorLabel(of: enemy) }
    }

    private func updateRegrowth(_ dt: CGFloat) {
        for tile in unlocked where !isRebuildingLand {
            regrowTimers[tile, default: 0] += dt
            if regrowTimers[tile, default: 0] > 1.6 {
                regrowTimers[tile] = 0
                spawnResource(on: tile, animated: true)
            }
            if enemies.filter({ $0.tile == tile }).count < World.tiles[tile].slimeCount {
                enemyTimers[tile, default: 0] += dt
                if enemyTimers[tile, default: 0] > 8 {
                    enemyTimers[tile] = 0
                    spawnEnemy(on: tile)
                }
            }
        }
    }

    private func updateEnemies(_ dt: CGFloat) {
        for enemy in enemies where enemy.health > 0 {
            let kind = enemy.kind
            let dx = hero.position.x - enemy.node.position.x
            let dy = hero.position.y - enemy.node.position.y
            let distance = hypot(dx, dy)
            let chasing = !isDown && distance < kind.sight && distance > 1
            var motion = CGVector(dx: enemy.knockback.dx * dt, dy: enemy.knockback.dy * dt)
            enemy.knockback.dx *= max(0, 1 - dt * 9)
            enemy.knockback.dy *= max(0, 1 - dt * 9)

            if kind == .slime {
                // Slimes hop: they only move while in the air.
                enemy.hopPhase += dt * 1.2
                if enemy.hopPhase >= 1 {
                    enemy.hopPhase -= 1
                    if chasing {
                        enemy.heading = CGVector(dx: dx / distance, dy: dy / distance)
                    } else if Bool.random() {
                        let angle = CGFloat.random(in: 0...(2 * .pi))
                        enemy.heading = CGVector(dx: cos(angle), dy: sin(angle))
                    } else {
                        enemy.heading = .zero
                    }
                }
                // Twelve frames: gather (0-1), in the air (2-9), land and wobble (10-11).
                let frame = min(enemy.frames.count - 1, Int(enemy.hopPhase * CGFloat(enemy.frames.count)))
                enemy.body.texture = enemy.frames[frame]
                if frame >= 2 && frame <= 9 {
                    motion.dx += enemy.heading.dx * kind.speed * 0.5 * dt
                    motion.dy += enemy.heading.dy * kind.speed * 0.5 * dt
                }
            } else {
                enemy.thinkTimer -= dt
                if chasing {
                    enemy.heading = CGVector(dx: dx / distance, dy: dy / distance)
                } else if enemy.thinkTimer <= 0 {
                    enemy.thinkTimer = .random(in: 1...2.5)
                    if Int.random(in: 0..<3) == 0 {
                        enemy.heading = .zero
                    } else {
                        let angle = CGFloat.random(in: 0...(2 * .pi))
                        enemy.heading = CGVector(dx: cos(angle), dy: sin(angle))
                    }
                }
                var speed = kind.speed * (chasing ? 1 : 0.5)
                if kind == .scorpion, chasing {
                    // Scorpions lunge in short dashes.
                    enemy.dashTimer -= dt
                    if enemy.dashTimer <= 0 {
                        enemy.dashTimer = .random(in: 2...3.2)
                        enemy.dashing = 0.35
                    }
                }
                if enemy.dashing > 0 {
                    enemy.dashing -= dt
                    speed *= 2.4
                }
                if kind == .bat {
                    // Bats flutter in wavy lines.
                    enemy.heading = CGVector(dx: enemy.heading.dx + sin(enemy.clock * 5) * 0.4, dy: enemy.heading.dy + cos(enemy.clock * 4) * 0.4)
                    enemy.body.position = CGPoint(x: 0, y: 10 + sin(enemy.clock * 3) * 2)
                }
                let moving = hypot(enemy.heading.dx, enemy.heading.dy) > 0.1
                enemy.clock += dt * (moving || kind == .bat ? 1 : 0.3)
                enemy.body.texture = enemy.frames[Int(enemy.clock * kind.animationSpeed) % enemy.frames.count]
                motion.dx += enemy.heading.dx * speed * dt
                motion.dy += enemy.heading.dy * speed * dt
            }
            if abs(enemy.heading.dx) > 0.05 {
                let flipped: CGFloat = enemy.heading.dx < 0 ? -1 : 1
                if enemy.body.xScale * flipped < 0 { enemy.body.xScale = flipped * abs(enemy.body.xScale) }
            }

            let next = CGPoint(x: enemy.node.position.x + motion.dx, y: enemy.node.position.y + motion.dy)
            let nearCamp = landmarks.contains { hypot(next.x - $0.point.x, next.y - $0.point.y) < $0.clearance - 4 }
            if World.isInside(next, tile: enemy.tile, inset: 12), hasRoom(next, 6), !nearCamp { enemy.node.position = next }
            enemy.node.zPosition = depth(enemy.node.position.y)

            if !isDown, invulnerable <= 0 {
                let d = hypot(hero.position.x - enemy.node.position.x, (hero.position.y - enemy.node.position.y) * 1.3)
                if d < 12 + kind.frameSize.width * 0.12 { hurtHero(from: enemy) }
            }
        }
    }

    private func hurtHero(from enemy: Enemy) {
        invulnerable = 1.0
        addShake(0.25, strength: 3)
        hitStop = 0.06
        let dx = hero.position.x - enemy.node.position.x
        let dy = hero.position.y - enemy.node.position.y
        let length = max(1, hypot(dx, dy))
        velocity = CGVector(dx: dx / length * 170, dy: dy / length * 170)
        heroBody.color = .red
        heroBody.colorBlendFactor = 0.6
        heroBody.run(.sequence([.wait(forDuration: 0.15), .colorize(withColorBlendFactor: 0, duration: 0.15)]))
        guard !state.godMode else { return }
        let damage = Progress.enemyDamage(level: enemy.level)
        state.health = max(0, state.health - damage)
        SoundBank.shared.play(.hurt)
        hurtHaptic.impactOccurred()
        popText("-\(damage)", at: CGPoint(x: hero.position.x, y: hero.position.y + 36), color: UIColor(red: 1, green: 0.4, blue: 0.4, alpha: 1))
        if state.health <= 0 { knockOut() }
    }

    private func knockOut() {
        isDown = true
        state.isDown = true
        moveInput = .zero
        velocity = .zero
        joystickTouch = nil
        for node in [joystickRing, joystickKnob] { node.alpha = 0 }
        hero.run(.sequence([
            .group([.scaleY(to: 0.2, duration: 0.25), .fadeOut(withDuration: 0.4)]),
            .wait(forDuration: 1.6),
            .run { [weak self] in
                guard let self = self else { return }
                self.hero.position = self.spawnPoint
                self.cameraNode.position = self.hero.position
                self.state.health = self.state.maxHealth
                self.invulnerable = 1.5
                self.isDown = false
                self.state.isDown = false
            },
            .group([.scaleY(to: 1, duration: 0.25), .fadeIn(withDuration: 0.25)]),
        ]))
    }

    // MARK: - Unlocking land

    private func updateOffer() {
        var offer: UnlockOffer?
        if !isDown {
            var best: CGFloat = 36
            for tile in unlocked {
                for neighbor in World.neighbors(of: tile) where !unlocked.contains(neighbor) {
                    let d = World.distance(from: hero.position, toEdgeBetween: tile, and: neighbor)
                    if d < best {
                        best = d
                        let land = World.tiles[neighbor]
                        offer = UnlockOffer(tile: neighbor, price: land.price, level: land.requiredLevel)
                    }
                }
            }
        }
        if state.offer != offer { state.offer = offer }

        var station: Station?
        if !isDown {
            let shopFront = CGPoint(x: shopPosition.x + 14, y: shopPosition.y - 16)
            let forgeFront = CGPoint(x: forgePosition.x, y: forgePosition.y - 12)
            if hypot(hero.position.x - shopFront.x, hero.position.y - shopFront.y) < 36 { station = .shop }
            if hypot(hero.position.x - forgeFront.x, hero.position.y - forgeFront.y) < 34 { station = .forge }
        }
        if state.station != station { state.station = station }
    }

    private func unlock(_ tile: Int) {
        guard !unlocked.contains(tile), state.level >= World.tiles[tile].requiredLevel, state.spendCoins(World.tiles[tile].price) else { return }
        state.noteBought(tile)
        raise([tile])
    }

    /// Lifts tiles out of the sea, joins them to the land with a fresh rounded coast and fills them.
    private func raise(_ tiles: [Int]) {
        let fresh = tiles.filter { !unlocked.contains($0) }
        guard !fresh.isEmpty else { return }
        unlocked.formUnion(fresh)
        state.offer = nil
        SoundBank.shared.play(.unlock, pitchJitter: 0)
        hurtHaptic.impactOccurred()
        addShake(0.3, strength: 2)

        // Building the coast takes a moment, so it happens off the main thread.
        let renderer = landRenderer
        let all = unlocked
        isRebuildingLand = true
        DispatchQueue.global(qos: .userInitiated).async { [weak self] in
            let result = renderer.render(unlocked: all)
            DispatchQueue.main.async {
                guard let self = self else { return }
                self.isRebuildingLand = false
                if let result = result { self.apply(result, animated: true) }
                for tile in fresh { self.populate(tile: tile, animated: true) }
            }
        }
        for tile in fresh {
            if let ghost = ghosts.removeValue(forKey: tile) {
                ghost.run(.sequence([.fadeOut(withDuration: 0.5), .removeFromParent()]))
            }
            if let lock = lockSigns.removeValue(forKey: tile) {
                lock.removeAllActions()
                lock.run(.sequence([.group([.scale(to: 2, duration: 0.25), .fadeOut(withDuration: 0.25)]), .removeFromParent()]))
            }
        }
        refreshLocks()
        state.unlockedTiles = unlocked
        state.onSave?()
        if fresh.count == 1 {
            let c = World.center(of: fresh[0])
            let colors: [UIColor] = [.white, .yellow, .systemPink, .cyan, .orange]
            for i in 0..<10 {
                run(.sequence([.wait(forDuration: Double(i) * 0.08), .run { [weak self] in
                    guard let self = self else { return }
                    let p = CGPoint(x: (self.hero.position.x + c.x) / 2 + .random(in: -90...90), y: (self.hero.position.y + c.y) / 2 + .random(in: -70...70))
                    self.burst(at: p, color: colors[i % colors.count], count: 12)
                }]))
            }
        }
    }

    /// A lock floats just past the edge of every tile for sale next to the land the player owns.
    private func refreshLocks() {
        for tile in 0..<World.tileCount where !unlocked.contains(tile) {
            let owned = World.neighbors(of: tile).filter { unlocked.contains($0) }
            guard let from = owned.min(by: { hypot(World.center(of: $0).x, World.center(of: $0).y) < hypot(World.center(of: $1).x, World.center(of: $1).y) }) else {
                continue
            }
            let p = World.center(of: from)
            let q = World.center(of: tile)
            let length = hypot(q.x - p.x, q.y - p.y)
            let spot = CGPoint(x: (p.x + q.x) / 2 + (q.x - p.x) / length * 26, y: (p.y + q.y) / 2 + (q.y - p.y) / length * 26)
            if let lock = lockSigns[tile] {
                lock.position = spot
                continue
            }
            let lock = SKSpriteNode(texture: Art.texture("ui_lock"))
            lock.position = spot
            lock.zPosition = 4
            lock.run(.repeatForever(.sequence([
                .moveBy(x: 0, y: 4, duration: 0.8),
                .moveBy(x: 0, y: -4, duration: 0.8),
            ])))
            world.addChild(lock)
            lockSigns[tile] = lock
        }
    }

    // MARK: - Debug

    private func debug(_ action: DebugAction) {
        state.beginDebug()
        switch action {
        case .unlockAll:
            raise(Array(0..<World.tileCount))
        case .killEnemies:
            for enemy in enemies {
                enemy.health = min(enemy.health, 0.01)
                hit(enemy)
            }
        case .teleportHome:
            hero.position = spawnPoint
            cameraNode.position = hero.position
        case .unlockRing(let ring):
            raise((0..<World.tileCount).filter { World.ring(of: $0) <= ring })
        case .unlockTier(let tier):
            raise((0..<World.tileCount).filter { World.tiles[$0].tier <= tier })
        case .spawnEnemies(let count):
            if let tile = World.tile(at: hero.position) {
                for _ in 0..<count { spawnEnemy(on: tile, near: hero.position) }
            }
        }
    }

    // MARK: - Effects

    private func burst(at point: CGPoint, color: UIColor, count: Int) {
        for _ in 0..<count {
            let size = CGFloat(Int.random(in: 1...3))
            let particle = SKSpriteNode(color: color, size: CGSize(width: size, height: size))
            particle.position = point
            particle.zPosition = 320
            world.addChild(particle)
            let angle = CGFloat.random(in: 0...(2 * .pi))
            let distance = CGFloat.random(in: 6...20)
            particle.run(.sequence([
                .group([
                    .moveBy(x: cos(angle) * distance, y: sin(angle) * distance + 6, duration: 0.35),
                    .sequence([.wait(forDuration: 0.2), .fadeOut(withDuration: 0.2)]),
                ]),
                .removeFromParent(),
            ]))
        }
    }

    private func updateWaves(_ dt: CGFloat) {
        waveTimer -= dt
        guard waveTimer <= 0 else { return }
        waveTimer = 0.08
        let visible = CGSize(width: size.width * cameraNode.xScale, height: size.height * cameraNode.yScale)
        let sparkle = SKSpriteNode(color: UIColor(white: 1, alpha: 0.7), size: CGSize(width: CGFloat(Int.random(in: 3...6)), height: 1))
        sparkle.position = CGPoint(x: cameraNode.position.x + .random(in: -visible.width / 2...visible.width / 2),
                                   y: cameraNode.position.y + .random(in: -visible.height / 2...visible.height / 2))
        sparkle.zPosition = 0.5
        sparkle.alpha = 0
        world.addChild(sparkle)
        sparkle.run(.sequence([
            .group([.fadeIn(withDuration: 0.5), .moveBy(x: 3, y: 0, duration: 0.5)]),
            .group([.fadeOut(withDuration: 0.7), .moveBy(x: 3, y: 0, duration: 0.7)]),
            .removeFromParent(),
        ]))
    }

    private func updateCamera(_ dt: CGFloat) {
        let target = CGPoint(x: hero.position.x, y: hero.position.y + 12)
        let blend = min(1, dt * 5)
        var position = CGPoint(x: cameraNode.position.x + (target.x - cameraNode.position.x) * blend,
                               y: cameraNode.position.y + (target.y - cameraNode.position.y) * blend)
        if shake > 0 {
            shake -= dt
            position.x += .random(in: -shakeStrength...shakeStrength)
            position.y += .random(in: -shakeStrength...shakeStrength)
        } else {
            shakeStrength = 0
        }
        cameraNode.position = position
    }

    // MARK: - Touch controls (drag anywhere)

    override func touchesBegan(_ touches: Set<UITouch>, with event: UIEvent?) {
        if let current = joystickTouch, current.phase == .ended || current.phase == .cancelled || !(event?.allTouches?.contains(current) ?? false) {
            releaseJoystick()
        }
        guard !isDown, joystickTouch == nil, let touch = touches.first else { return }
        let point = touch.location(in: cameraNode)
        joystickTouch = touch
        joystickOrigin = point
        for node in [joystickRing, joystickKnob] {
            node.removeAllActions()
            node.position = point
            node.alpha = 1
        }
    }

    override func touchesMoved(_ touches: Set<UITouch>, with event: UIEvent?) {
        guard let touch = joystickTouch, touches.contains(touch) else { return }
        let point = touch.location(in: cameraNode)
        var offset = CGVector(dx: point.x - joystickOrigin.x, dy: point.y - joystickOrigin.y)
        let length = hypot(offset.dx, offset.dy)
        let radius: CGFloat = 26
        if length > radius { offset = CGVector(dx: offset.dx / length * radius, dy: offset.dy / length * radius) }
        joystickKnob.position = CGPoint(x: joystickOrigin.x + offset.dx, y: joystickOrigin.y + offset.dy)
        moveInput = length < 2 ? .zero : CGVector(dx: offset.dx / radius, dy: offset.dy / radius)
    }

    override func touchesEnded(_ touches: Set<UITouch>, with event: UIEvent?) {
        guard let touch = joystickTouch, touches.contains(touch) else { return }
        joystickTouch = nil
        moveInput = .zero
        for node in [joystickRing, joystickKnob] { node.run(.fadeOut(withDuration: 0.15)) }
    }

    override func touchesCancelled(_ touches: Set<UITouch>, with event: UIEvent?) {
        touchesEnded(touches, with: event)
    }
}
