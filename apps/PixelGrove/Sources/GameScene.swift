import SpriteKit
import UIKit

final class Zombie {
    let node = SKNode()
    let body = SKSpriteNode()
    let style: Int
    var health = 3
    var speed: CGFloat
    var heading = CGVector(dx: 0, dy: -1)
    var walkTime = CGFloat.random(in: 0...1)
    var attackCooldown: CGFloat = 0
    var isDead = false

    init(position: CGPoint, style: Int) {
        self.style = style
        speed = CGFloat.random(in: 16...30)
        node.position = position
        let shadow = SKSpriteNode(texture: Effects.shadow)
        shadow.position = CGPoint(x: 0, y: 1)
        node.addChild(shadow)
        body.anchorPoint = CGPoint(x: 0.5, y: 0.04)
        body.size = CGSize(width: SpriteSheet.frameWidth, height: SpriteSheet.frameHeight)
        node.addChild(body)
    }
}

private struct Bullet {
    let node: SKSpriteNode
    let velocity: CGVector
    var life: CGFloat
}

final class GameScene: SKScene {
    let state: GameState
    private let map = TownMap()
    private let world = SKNode()
    private let cameraNode = SKCameraNode()
    private var roofs: [SKSpriteNode] = []
    private var roofAlpha: CGFloat = 1

    private let heroSheet = SpriteSheet(name: "hero")
    private let zombieSheets = (0..<3).map { SpriteSheet(name: "zombie_\($0)") }
    private let hero = SKNode()
    private let heroBody = SKSpriteNode()
    private var heroFacing = CGVector(dx: 0, dy: -1)
    private var heroWalk: CGFloat = 0
    private var health: CGFloat = 100
    private var hurtCooldown: CGFloat = 0
    private var aimTime: CGFloat = 0
    private var fireCooldown: CGFloat = 0

    private var zombies: [Zombie] = []
    private var bullets: [Bullet] = []
    private var decals: [SKNode] = []
    private var flowField: [Int32] = []
    private var flowTimer: CGFloat = 0
    private var wave = 1
    private var toSpawn = 0
    private var spawnTimer: CGFloat = 0
    private var waveDelay: CGFloat = 0
    private var kills = 0

    private var moveInput = CGVector.zero
    private var joystickTouch: UITouch?
    private var joystickOrigin = CGPoint.zero
    private let joystickRing = SKShapeNode(circleOfRadius: 44)
    private let joystickKnob = SKShapeNode(circleOfRadius: 16)
    private let vignette = SKSpriteNode(texture: Effects.vignette)
    private let damageFlash = SKSpriteNode(color: .red, size: CGSize(width: 10, height: 10))

    private var shakeTime: CGFloat = 0
    private var publishTimer: CGFloat = 0
    private var lastUpdate: TimeInterval = 0
    private var isSetUp = false
    private let haptics = UIImpactFeedbackGenerator(style: .light)

    init(size: CGSize, state: GameState) {
        self.state = state
        super.init(size: size)
        scaleMode = .resizeFill
    }

    required init?(coder aDecoder: NSCoder) {
        fatalError("init(coder:) is not supported")
    }

    // MARK: - Setup

    override func didMove(to view: SKView) {
        guard !isSetUp else { return }
        isSetUp = true
        backgroundColor = UIColor(red: 0.16, green: 0.13, blue: 0.11, alpha: 1)
        addChild(world)
        addChild(cameraNode)
        camera = cameraNode
        roofs = map.addLayers(to: world, groundZ: 0, roofZ: 500)

        hero.position = map.spawnPoint
        let shadow = SKSpriteNode(texture: Effects.shadow)
        shadow.position = CGPoint(x: 0, y: 1)
        hero.addChild(shadow)
        heroBody.anchorPoint = CGPoint(x: 0.5, y: 0.04)
        heroBody.size = CGSize(width: SpriteSheet.frameWidth, height: SpriteSheet.frameHeight)
        hero.addChild(heroBody)
        world.addChild(hero)

        vignette.zPosition = 900
        cameraNode.addChild(vignette)
        damageFlash.alpha = 0
        damageFlash.zPosition = 901
        cameraNode.addChild(damageFlash)
        for node in [joystickRing, joystickKnob] {
            node.zPosition = 950
            node.alpha = 0
            cameraNode.addChild(node)
        }
        joystickRing.strokeColor = UIColor(white: 1, alpha: 0.35)
        joystickRing.lineWidth = 1.5
        joystickRing.fillColor = UIColor(white: 1, alpha: 0.05)
        joystickKnob.strokeColor = .clear
        joystickKnob.fillColor = UIColor(white: 1, alpha: 0.45)

        state.onStart = { [weak self] in self?.startGame() }
        layout()
        cameraNode.position = hero.position
        updateHeroSprite()
        publish()
    }

    override func didChangeSize(_ oldSize: CGSize) {
        guard isSetUp else { return }
        layout()
    }

    private func layout() {
        // Whole device pixels per art pixel keep the pixel art crisp; about 300 art pixels fit vertically.
        let screenScale = view?.contentScaleFactor ?? UIScreen.main.scale
        let pixelsPerArtPixel = max(1, (min(size.width, size.height) * screenScale / 300).rounded())
        cameraNode.setScale(screenScale / pixelsPerArtPixel)
        // Overlay nodes are children of the camera, so they are sized in screen points.
        vignette.size = CGSize(width: size.width * 1.15, height: size.height * 1.15)
        damageFlash.size = size
    }

    // MARK: - Game flow

    private func startGame() {
        for zombie in zombies { zombie.node.removeFromParent() }
        zombies.removeAll()
        for bullet in bullets { bullet.node.removeFromParent() }
        bullets.removeAll()
        for decal in decals { decal.removeFromParent() }
        decals.removeAll()
        hero.position = map.spawnPoint
        heroBody.removeAllActions()
        heroBody.zRotation = 0
        heroBody.alpha = 1
        heroBody.colorBlendFactor = 0
        health = 100
        kills = 0
        wave = 1
        toSpawn = zombieCount(for: 1)
        waveDelay = 1.5
        state.phase = .playing
        showBanner("Wave 1")
        publish()
    }

    private func zombieCount(for wave: Int) -> Int { 5 + wave * 3 }

    private func showBanner(_ text: String) {
        state.waveBanner = text
        run(.wait(forDuration: 2.2)) { [weak self] in
            if self?.state.waveBanner == text { self?.state.waveBanner = nil }
        }
    }

    private func gameOver() {
        state.phase = .gameOver
        moveInput = .zero
        joystickTouch = nil
        heroBody.run(.group([.rotate(toAngle: .pi / 2, duration: 0.3), .fadeAlpha(to: 0.6, duration: 0.3)]))
        addDecal(at: hero.position, scale: 1.6)
        UINotificationFeedbackGenerator().notificationOccurred(.error)
        publish()
    }

    // MARK: - Loop

    override func update(_ currentTime: TimeInterval) {
        let dt = lastUpdate == 0 ? 0 : CGFloat(min(currentTime - lastUpdate, 1.0 / 30))
        lastUpdate = currentTime
        let isPlaying = state.phase == .playing

        if isPlaying {
            updateHero(dt)
            updateWaves(dt)
            updateZombies(dt)
            autoShoot(dt)
        }
        updateBullets(dt)
        updateRoofs(dt)
        updateCamera(dt)

        publishTimer += dt
        if publishTimer > 0.1 {
            publishTimer = 0
            publish()
        }
    }

    private func depth(_ y: CGFloat) -> CGFloat { 100 + (map.height - y) / 10_000 }

    private func updateHero(_ dt: CGFloat) {
        hurtCooldown = max(0, hurtCooldown - dt)
        aimTime = max(0, aimTime - dt)
        let length = hypot(moveInput.dx, moveInput.dy)
        let speed: CGFloat = 78
        if length > 0.05 {
            move(hero, by: CGVector(dx: moveInput.dx * speed * dt, dy: moveInput.dy * speed * dt), radius: 4)
            heroWalk += dt * (4 + 6 * length)
            if aimTime == 0 { heroFacing = moveInput }
        } else {
            heroWalk = 0
        }
        updateHeroSprite()
        hero.zPosition = depth(hero.position.y)
    }

    private func updateHeroSprite() {
        let step = heroWalk == 0 ? 0 : Int(heroWalk) % 4
        let frame = heroSheet.texture(for: heroFacing, step: step, action: aimTime > 0)
        heroBody.texture = frame.texture
        heroBody.xScale = frame.mirrored ? -1 : 1
    }

    private func move(_ node: SKNode, by delta: CGVector, radius: CGFloat) {
        var position = node.position
        let stepX = CGPoint(x: position.x + delta.dx, y: position.y)
        if !map.isBlocked(stepX, radius: radius) { position = stepX }
        let stepY = CGPoint(x: position.x, y: position.y + delta.dy)
        if !map.isBlocked(stepY, radius: radius) { position = stepY }
        node.position = position
    }

    private func updateRoofs(_ dt: CGFloat) {
        // Roofs and canopies turn see-through while the hero walks behind them.
        let target: CGFloat = map.isUnderRoof(CGPoint(x: hero.position.x, y: hero.position.y + 12)) ? 0.45 : 1
        roofAlpha += (target - roofAlpha) * min(1, dt * 8)
        for roof in roofs { roof.alpha = roofAlpha }
    }

    private func updateCamera(_ dt: CGFloat) {
        let viewWidth = size.width * cameraNode.xScale, viewHeight = size.height * cameraNode.yScale
        var target = CGPoint(x: hero.position.x + heroFacing.dx * 20, y: hero.position.y + 20 + heroFacing.dy * 14)
        target.x = min(max(target.x, viewWidth / 2), map.width - viewWidth / 2)
        target.y = min(max(target.y, viewHeight / 2), map.height - viewHeight / 2)
        let blend = min(1, dt * 5)
        var position = CGPoint(x: cameraNode.position.x + (target.x - cameraNode.position.x) * blend,
                               y: cameraNode.position.y + (target.y - cameraNode.position.y) * blend)
        if shakeTime > 0 {
            shakeTime -= dt
            position.x += CGFloat.random(in: -1.5...1.5)
            position.y += CGFloat.random(in: -1.5...1.5)
        }
        cameraNode.position = position
    }

    // MARK: - Waves and zombies

    private func updateWaves(_ dt: CGFloat) {
        if waveDelay > 0 {
            waveDelay -= dt
            return
        }
        spawnTimer -= dt
        if toSpawn > 0 && spawnTimer <= 0 && zombies.count < 28 {
            spawnTimer = max(0.25, 0.9 - CGFloat(wave) * 0.05)
            if let point = map.randomStreetPoint(awayFrom: hero.position, minimum: 200, maximum: 420) {
                spawnZombie(at: point)
                toSpawn -= 1
            }
        }
        if toSpawn == 0 && zombies.allSatisfy({ $0.isDead }) {
            wave += 1
            toSpawn = zombieCount(for: wave)
            waveDelay = 3
            showBanner("Wave \(wave)")
            UINotificationFeedbackGenerator().notificationOccurred(.success)
        }
    }

    private func spawnZombie(at point: CGPoint) {
        let zombie = Zombie(position: point, style: Int.random(in: 0..<zombieSheets.count))
        zombie.speed += CGFloat(min(wave, 10)) * 1.2
        zombie.health = 3 + wave / 3
        zombie.node.alpha = 0
        zombie.node.run(.fadeIn(withDuration: 0.6))
        world.addChild(zombie.node)
        zombies.append(zombie)
    }

    private func updateZombies(_ dt: CGFloat) {
        flowTimer -= dt
        if flowTimer <= 0 {
            flowTimer = 0.35
            flowField = map.flowField(toward: hero.position)
        }
        let living = zombies.filter { !$0.isDead }
        for zombie in living {
            let position = zombie.node.position
            let toHero = CGVector(dx: hero.position.x - position.x, dy: hero.position.y - position.y)
            let distance = hypot(toHero.dx, toHero.dy)
            var desired = steeringDirection(from: position, toHero: toHero, distance: distance)

            // Keep a little space between zombies so they crowd instead of stacking.
            for other in living where other !== zombie {
                let dx = position.x - other.node.position.x, dy = position.y - other.node.position.y
                let gap = hypot(dx, dy)
                if gap > 0.01 && gap < 10 {
                    desired.dx += dx / gap * 0.6
                    desired.dy += dy / gap * 0.6
                }
            }
            let length = max(hypot(desired.dx, desired.dy), 0.001)
            let lunge: CGFloat = distance < 40 ? 1.35 : 1
            let step = zombie.speed * lunge * dt
            move(zombie.node, by: CGVector(dx: desired.dx / length * step, dy: desired.dy / length * step), radius: 4)
            zombie.heading = distance < 60 ? toHero : CGVector(dx: desired.dx, dy: desired.dy)
            zombie.walkTime += dt * zombie.speed / 7
            let frame = zombieSheets[zombie.style].texture(for: zombie.heading, step: Int(zombie.walkTime), action: distance < 40)
            zombie.body.texture = frame.texture
            zombie.body.xScale = frame.mirrored ? -1 : 1
            zombie.node.zPosition = depth(zombie.node.position.y)

            zombie.attackCooldown = max(0, zombie.attackCooldown - dt)
            if distance < 11 && zombie.attackCooldown == 0 && hurtCooldown == 0 {
                zombie.attackCooldown = 0.9
                hurtHero(from: position)
            }
        }
    }

    private func steeringDirection(from position: CGPoint, toHero: CGVector, distance: CGFloat) -> CGVector {
        if distance < 70 && map.hasLineOfSight(from: position, to: hero.position) { return toHero }
        let here = map.cell(at: position)
        guard flowField.count == map.columns * map.rows else { return toHero }
        var best: (column: Int, row: Int)?
        var bestValue = Int32.max
        for dr in -1...1 {
            for dc in -1...1 where dc != 0 || dr != 0 {
                let c = here.column + dc, r = here.row + dr
                guard c >= 0, r >= 0, c < map.columns, r < map.rows else { continue }
                let value = flowField[r * map.columns + c]
                // Diagonal steps need both side cells open, so zombies do not cut corners.
                if dc != 0 && dr != 0 && (map.isBlocked(column: here.column + dc, row: here.row) || map.isBlocked(column: here.column, row: here.row + dr)) { continue }
                if value >= 0 && value < bestValue {
                    bestValue = value
                    best = (c, r)
                }
            }
        }
        guard let target = best else { return toHero }
        let point = map.center(column: target.column, row: target.row)
        return CGVector(dx: point.x - position.x, dy: point.y - position.y)
    }

    private func hurtHero(from source: CGPoint) {
        health -= 12
        hurtCooldown = 0.35
        let away = CGVector(dx: hero.position.x - source.x, dy: hero.position.y - source.y)
        let length = max(hypot(away.dx, away.dy), 0.001)
        move(hero, by: CGVector(dx: away.dx / length * 6, dy: away.dy / length * 6), radius: 4)
        heroBody.run(.sequence([.colorize(with: .red, colorBlendFactor: 0.7, duration: 0), .wait(forDuration: 0.1), .colorize(withColorBlendFactor: 0, duration: 0.1)]))
        damageFlash.removeAllActions()
        damageFlash.alpha = 0.22
        damageFlash.run(.fadeOut(withDuration: 0.35))
        shakeTime = 0.2
        UIImpactFeedbackGenerator(style: .heavy).impactOccurred()
        world.addChild(Effects.burst(at: CGPoint(x: hero.position.x, y: hero.position.y + 18), colors: [UIColor(red: 0.6, green: 0.05, blue: 0.05, alpha: 1)], count: 10, speed: 40, z: 300))
        if health <= 0 {
            health = 0
            gameOver()
        }
    }

    // MARK: - Shooting

    /// Fires automatically at the closest zombie the hero can see; the pistol never runs out.
    private func autoShoot(_ dt: CGFloat) {
        fireCooldown = max(0, fireCooldown - dt)
        guard fireCooldown == 0 else { return }
        let eye = CGPoint(x: hero.position.x, y: hero.position.y + 6)
        var target: Zombie?
        var bestDistance: CGFloat = 200
        for zombie in zombies where !zombie.isDead {
            let d = hypot(zombie.node.position.x - hero.position.x, zombie.node.position.y - hero.position.y)
            if d < bestDistance && map.hasLineOfSight(from: eye, to: CGPoint(x: zombie.node.position.x, y: zombie.node.position.y + 6)) {
                bestDistance = d
                target = zombie
            }
        }
        guard let zombie = target else { return }
        fireCooldown = 0.3
        aimTime = 0.45

        let aimPoint = CGPoint(x: zombie.node.position.x, y: zombie.node.position.y + 16)
        heroFacing = CGVector(dx: aimPoint.x - hero.position.x, dy: aimPoint.y - hero.position.y - 16)
        updateHeroSprite()
        let muzzle = muzzlePoint()
        let dx = aimPoint.x - muzzle.x, dy = aimPoint.y - muzzle.y
        let length = max(hypot(dx, dy), 0.001)
        let direction = CGVector(dx: dx / length, dy: dy / length)
        let spread = CGFloat.random(in: -0.04...0.04)
        let velocity = CGVector(dx: (direction.dx * cos(spread) - direction.dy * sin(spread)) * 620,
                                dy: (direction.dx * sin(spread) + direction.dy * cos(spread)) * 620)

        let tracer = SKSpriteNode(color: UIColor(red: 1, green: 0.93, blue: 0.6, alpha: 1), size: CGSize(width: 7, height: 1.2))
        tracer.position = muzzle
        tracer.zRotation = atan2(velocity.dy, velocity.dx)
        tracer.zPosition = 400
        tracer.blendMode = .add
        world.addChild(tracer)
        bullets.append(Bullet(node: tracer, velocity: velocity, life: 0.6))

        let flash = SKSpriteNode(texture: Effects.muzzleFlash)
        flash.position = muzzle
        flash.zPosition = 401
        flash.blendMode = .add
        flash.zRotation = CGFloat.random(in: 0...(.pi))
        world.addChild(flash)
        flash.run(.sequence([.wait(forDuration: 0.04), .removeFromParent()]))
        let glow = SKSpriteNode(texture: Effects.glow)
        glow.position = muzzle
        glow.zPosition = 399
        glow.blendMode = .add
        glow.setScale(1.6)
        world.addChild(glow)
        glow.run(.sequence([.fadeOut(withDuration: 0.12), .removeFromParent()]))

        let casing = SKSpriteNode(color: UIColor(red: 0.9, green: 0.72, blue: 0.3, alpha: 1), size: CGSize(width: 1, height: 1))
        casing.position = CGPoint(x: hero.position.x, y: hero.position.y + 20)
        casing.zPosition = hero.zPosition + 0.001
        world.addChild(casing)
        let side: CGFloat = heroFacing.dx >= 0 ? -1 : 1
        casing.run(.sequence([
            .group([.moveBy(x: side * CGFloat.random(in: 6...10), y: -18, duration: 0.3), .rotate(byAngle: 6, duration: 0.3)]),
            .wait(forDuration: 1.5), .fadeOut(withDuration: 0.5), .removeFromParent()
        ]))
        shakeTime = max(shakeTime, 0.05)
        haptics.impactOccurred(intensity: 0.45)
    }

    private func muzzlePoint() -> CGPoint {
        let p = hero.position
        if abs(heroFacing.dx) > abs(heroFacing.dy) {
            return CGPoint(x: p.x + (heroFacing.dx > 0 ? 12 : -12), y: p.y + 25)
        }
        return heroFacing.dy > 0 ? CGPoint(x: p.x + 5, y: p.y + 34) : CGPoint(x: p.x - 0.5, y: p.y + 13)
    }

    private func updateBullets(_ dt: CGFloat) {
        var remaining: [Bullet] = []
        for var bullet in bullets {
            bullet.life -= dt
            let start = bullet.node.position
            var hit = false
            // Sub-steps so fast bullets never skip over a zombie or a thin wall.
            for step in 1...4 {
                let t = CGFloat(step) / 4
                let point = CGPoint(x: start.x + bullet.velocity.dx * dt * t, y: start.y + bullet.velocity.dy * dt * t)
                if let zombie = zombies.first(where: { !$0.isDead && abs($0.node.position.x - point.x) < 6 && point.y - $0.node.position.y > 2 && point.y - $0.node.position.y < 34 }) {
                    damage(zombie, direction: bullet.velocity, at: point)
                    hit = true
                    break
                }
                if map.isBlocked(CGPoint(x: point.x, y: point.y - 14)) {
                    world.addChild(Effects.burst(at: point, colors: [.white, UIColor(white: 0.6, alpha: 1)], count: 6, speed: 50, z: 450))
                    hit = true
                    break
                }
                bullet.node.position = point
            }
            if hit || bullet.life <= 0 {
                bullet.node.removeFromParent()
            } else {
                remaining.append(bullet)
            }
        }
        bullets = remaining
    }

    private func damage(_ zombie: Zombie, direction: CGVector, at point: CGPoint) {
        zombie.health -= 1
        let length = max(hypot(direction.dx, direction.dy), 0.001)
        let push = CGVector(dx: direction.dx / length * 5, dy: direction.dy / length * 5)
        move(zombie.node, by: push, radius: 4)
        zombie.body.run(.sequence([.colorize(with: UIColor(red: 1, green: 0.35, blue: 0.3, alpha: 1), colorBlendFactor: 0.85, duration: 0), .wait(forDuration: 0.06), .colorize(withColorBlendFactor: 0, duration: 0.08)]))
        let angle = atan2(direction.dy, direction.dx)
        world.addChild(Effects.burst(at: point, colors: [UIColor(red: 0.75, green: 0.08, blue: 0.08, alpha: 1), UIColor(red: 0.35, green: 0.02, blue: 0.02, alpha: 1)],
                                     count: 14, speed: 70, angle: angle, spread: 1.2, z: 450))
        if Int.random(in: 0..<2) == 0 { addDecal(at: CGPoint(x: zombie.node.position.x + push.dx * 2, y: zombie.node.position.y + push.dy * 2), scale: 0.6) }
        guard zombie.health <= 0 else { return }

        zombie.isDead = true
        kills += 1
        zombies.removeAll { $0 === zombie }
        let fallSide: CGFloat = direction.dx >= 0 ? -1 : 1
        zombie.body.removeAllActions()
        zombie.body.colorBlendFactor = 0
        addDecal(at: zombie.node.position, scale: 1.3)
        zombie.node.zPosition = 3
        zombie.body.run(.sequence([
            .group([.rotate(toAngle: fallSide * .pi / 2, duration: 0.22), .colorize(with: .black, colorBlendFactor: 0.35, duration: 0.22)]),
            .wait(forDuration: 5), .fadeOut(withDuration: 1)
        ]))
        zombie.node.run(.sequence([.wait(forDuration: 6.1), .removeFromParent()]))
        shakeTime = max(shakeTime, 0.1)
        haptics.impactOccurred(intensity: 0.8)
    }

    private func addDecal(at point: CGPoint, scale: CGFloat) {
        let splat = SKSpriteNode(texture: Effects.bloodSplats.randomElement())
        splat.position = point
        splat.zPosition = 2
        splat.setScale(scale)
        splat.xScale *= Bool.random() ? 1 : -1
        world.addChild(splat)
        decals.append(splat)
        splat.run(.sequence([.wait(forDuration: 40), .fadeOut(withDuration: 3), .removeFromParent()]))
        if decals.count > 90 { decals.removeFirst().removeFromParent() }
    }

    // MARK: - Interface state

    private func publish() {
        state.health = health / 100
        state.kills = kills
        state.wave = wave
        state.playerOnMap = CGPoint(x: hero.position.x / map.width, y: 1 - hero.position.y / map.height)
        state.zombiesOnMap = zombies.filter { !$0.isDead }.map { CGPoint(x: $0.node.position.x / map.width, y: 1 - $0.node.position.y / map.height) }
        let street = map.streetName(near: hero.position)
        if street != state.streetName { state.streetName = street }
    }

    // MARK: - Touch controls

    override func touchesBegan(_ touches: Set<UITouch>, with event: UIEvent?) {
        guard state.phase == .playing, joystickTouch == nil, let touch = touches.first else { return }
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
        let radius: CGFloat = 44
        if length > radius { offset = CGVector(dx: offset.dx / length * radius, dy: offset.dy / length * radius) }
        joystickKnob.position = CGPoint(x: joystickOrigin.x + offset.dx, y: joystickOrigin.y + offset.dy)
        moveInput = length < 6 ? .zero : CGVector(dx: offset.dx / radius, dy: offset.dy / radius)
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
