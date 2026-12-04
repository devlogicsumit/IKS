#include "vyuha.h"
#include <WiFi.h>
#include <esp_now.h>
#include <math.h>
#include <string.h>

constexpr uint8_t MAX_ROBOTS = 3;
constexpr uint32_t PEER_TIMEOUT_MS         = 600;
constexpr uint32_t TX_PERIOD_MS            = 50;   // 20 Hz ESP-NOW broadcast
constexpr uint32_t FORMATION_HYST_MS       = 1200; // Anti-oscillation dwell
constexpr float    FORMATION_ZONE_HYST_CM  = 25.0f;
constexpr uint32_t ROLE_HYST_MS            = 800;
constexpr float    ROLE_DIST_HYST_CM       = 20.0f;
constexpr uint32_t CHAKRA_ROTATE_PERIOD_MS = 4000;

struct __attribute__((packed)) VyuhaPacket {
    uint8_t  magic;       // 0x53 ('S' Sutradhara)
    uint8_t  robot_id;    // 1..3
    uint8_t  role;
    uint8_t  formation;
    uint8_t  ball_seen;
    uint8_t  has_ball;
    float    pos_x_cm;
    float    pos_y_cm;
    float    ball_dist_cm;
    float    ball_x_cm;
    float    ball_y_cm;
    uint32_t seq;
};

struct PeerState {
    bool alive;
    uint32_t last_rx_ms;
    VyuhaPacket pkt;
};

static uint8_t g_my_id = 1;
static PeerState g_peers[MAX_ROBOTS + 1]; // indexed 1..3
static VyuhaRole g_my_role = VyuhaRole::YODDHA;
static VyuhaFormation g_formation = VyuhaFormation::CHAKRA;
static uint32_t g_last_formation_switch_ms = 0;
static uint32_t g_last_role_switch_ms = 0;
static uint32_t g_last_tx_ms = 0;
static uint32_t g_tx_seq = 0;
static bool g_comms_lost = true;
static uint8_t g_alive_peers = 0;

static const uint8_t BROADCAST_MAC[6] = {0xFF, 0xFF, 0xFF, 0xFF, 0xFF, 0xFF};

static void onEspNowRecv(const uint8_t* /*mac*/, const uint8_t* data, int len) {
    if (len != static_cast<int>(sizeof(VyuhaPacket))) return;
    VyuhaPacket pkt;
    memcpy(&pkt, data, sizeof(pkt));
    if (pkt.magic != 0x53 || pkt.robot_id < 1 || pkt.robot_id > MAX_ROBOTS || pkt.robot_id == g_my_id) return;

    g_peers[pkt.robot_id].pkt = pkt;
    g_peers[pkt.robot_id].last_rx_ms = millis();
    g_peers[pkt.robot_id].alive = true;
}

void initVyuha(uint8_t my_id) {
    g_my_id = (my_id >= 1 && my_id <= MAX_ROBOTS) ? my_id : 1;
    memset(g_peers, 0, sizeof(g_peers));

    WiFi.mode(WIFI_STA);
    WiFi.disconnect();
    if (esp_now_init() == ESP_OK) {
        esp_now_register_recv_cb(onEspNowRecv);
        esp_now_peer_info_t peer{};
        memcpy(peer.peer_addr, BROADCAST_MAC, 6);
        peer.channel = 0;
        peer.encrypt = false;
        esp_now_add_peer(&peer);
    }
    g_my_role = (g_my_id == 1) ? VyuhaRole::YODDHA :
                (g_my_id == 2) ? VyuhaRole::RAKSHAKA : VyuhaRole::SUTRADHARA;
}

static float dist2d(float x1, float y1, float x2, float y2) {
    return hypotf(x2 - x1, y2 - y1);
}

void updateVyuha(uint32_t now_ms, float my_x_cm, float my_y_cm,
                 bool ball_seen, float ball_x_cm, float ball_y_cm, bool has_ball) {
    // 1. Prune stale peers
    g_alive_peers = 0;
    for (uint8_t id = 1; id <= MAX_ROBOTS; ++id) {
        if (id == g_my_id) continue;
        if (g_peers[id].alive && (now_ms - g_peers[id].last_rx_ms > PEER_TIMEOUT_MS)) {
            g_peers[id].alive = false;
        }
        if (g_peers[id].alive) g_alive_peers++;
    }
    g_comms_lost = (g_alive_peers == 0);

    // Populate self slot for unified arbitration
    float my_ball_dist = ball_seen ? dist2d(my_x_cm, my_y_cm, ball_x_cm, ball_y_cm) : 999.0f;
    g_peers[g_my_id].alive = true;
    g_peers[g_my_id].pkt = {0x53, g_my_id, static_cast<uint8_t>(g_my_role),
                            static_cast<uint8_t>(g_formation), static_cast<uint8_t>(ball_seen),
                            static_cast<uint8_t>(has_ball), my_x_cm, my_y_cm,
                            my_ball_dist, ball_x_cm, ball_y_cm, g_tx_seq};

    // 2. Lost-comm failsafe: independent conservative mode
    if (g_comms_lost) {
        g_formation = VyuhaFormation::KURMA;
        g_my_role = (ball_seen && my_ball_dist < 65.0f) || (g_my_id == 1)
                        ? VyuhaRole::YODDHA
                        : VyuhaRole::RAKSHAKA;
    } else {
        // Fuse ball Y position across team (field coords: -90 defense .. +90 attack)
        float fused_ball_y = ball_y_cm;
        bool any_ball = ball_seen;
        if (!ball_seen) {
            for (uint8_t id = 1; id <= MAX_ROBOTS; ++id) {
                if (g_peers[id].alive && g_peers[id].pkt.ball_seen) {
                    fused_ball_y = g_peers[id].pkt.ball_y_cm;
                    any_ball = true;
                    break;
                }
            }
        }

        // 3. Formation state machine with spatial + temporal hysteresis
        if (now_ms - g_last_formation_switch_ms >= FORMATION_HYST_MS) {
            VyuhaFormation next_f = g_formation;
            if (!any_ball) {
                next_f = VyuhaFormation::CHAKRA;
            } else if (g_formation == VyuhaFormation::KURMA) {
                if (fused_ball_y > -10.0f + FORMATION_ZONE_HYST_CM) next_f = VyuhaFormation::CHAKRA;
            } else if (g_formation == VyuhaFormation::GARUDA) {
                if (fused_ball_y < 25.0f - FORMATION_ZONE_HYST_CM) next_f = VyuhaFormation::CHAKRA;
            } else { // CHAKRA
                if (fused_ball_y > 25.0f + FORMATION_ZONE_HYST_CM) next_f = VyuhaFormation::GARUDA;
                else if (fused_ball_y < -20.0f - FORMATION_ZONE_HYST_CM) next_f = VyuhaFormation::KURMA;
            }
            if (next_f != g_formation) {
                g_formation = next_f;
                g_last_formation_switch_ms = now_ms;
            }
        }

        // 4. Deterministic Role Arbitration (works for 3 robots and 2-robot fallback)
        //    - Lowest Y (closest to own goal) -> RAKSHAKA (keeper)
        //    - Closest remaining robot to ball (with hysteresis) -> YODDHA (striker)
        //    - Remaining third robot (if 3 alive) -> SUTRADHARA (coordinator/wing)
        if (now_ms - g_last_role_switch_ms >= ROLE_HYST_MS) {
            uint8_t keeper_id = 0;
            float min_y = 1e6f;
            for (uint8_t id = 1; id <= MAX_ROBOTS; ++id) {
                if (!g_peers[id].alive) continue;
                if (g_peers[id].pkt.pos_y_cm < min_y) {
                    min_y = g_peers[id].pkt.pos_y_cm;
                    keeper_id = id;
                }
            }

            uint8_t striker_id = 0;
            float best_score = 1e6f;
            for (uint8_t id = 1; id <= MAX_ROBOTS; ++id) {
                if (!g_peers[id].alive || id == keeper_id) continue;
                float d = g_peers[id].pkt.ball_seen ? g_peers[id].pkt.ball_dist_cm : 400.0f;
                // Hysteresis bonus for incumbent YODDHA prevents rapid swapping
                if (g_peers[id].pkt.role == static_cast<uint8_t>(VyuhaRole::YODDHA)) {
                    d -= ROLE_DIST_HYST_CM;
                }
                if (g_formation == VyuhaFormation::CHAKRA) {
                    uint8_t phase_id = static_cast<uint8_t>((now_ms / CHAKRA_ROTATE_PERIOD_MS) % MAX_ROBOTS) + 1;
                    if (id == phase_id) d -= 12.0f;
                }
                if (d < best_score) {
                    best_score = d;
                    striker_id = id;
                }
            }

            VyuhaRole new_role = VyuhaRole::SUTRADHARA;
            if (g_my_id == keeper_id) new_role = VyuhaRole::RAKSHAKA;
            else if (g_my_id == striker_id) new_role = VyuhaRole::YODDHA;
            else if (g_alive_peers == 1) {
                // 2-robot fallback: never assign SUTRADHARA when only 2 robots exist
                new_role = (g_my_id == keeper_id) ? VyuhaRole::RAKSHAKA : VyuhaRole::YODDHA;
            }

            if (new_role != g_my_role) {
                g_my_role = new_role;
                g_last_role_switch_ms = now_ms;
            }
        }
    }

    // 5. Periodic broadcast
    if (now_ms - g_last_tx_ms >= TX_PERIOD_MS) {
        g_last_tx_ms = now_ms;
        g_tx_seq++;
        VyuhaPacket out = g_peers[g_my_id].pkt;
        esp_now_send(BROADCAST_MAC, reinterpret_cast<const uint8_t*>(&out), sizeof(out));
    }
}

VyuhaRole getMyRole() { return g_my_role; }
VyuhaFormation getCurrentFormation() { return g_formation; }
uint8_t getAlivePeerCount() { return g_alive_peers; }
bool isCommsLost() { return g_comms_lost; }

VyuhaTarget computeRoleTarget(float ball_x_cm, float ball_y_cm, bool ball_seen) {
    VyuhaTarget t{0.0f, -65.0f, 0.0f, false};

    if (g_my_role == VyuhaRole::RAKSHAKA) {
        // Stay across own goal mouth (-75 cm Y) tracking ball X within [-28, +28] cm
        float clamp_x = fmaxf(-28.0f, fminf(28.0f, ball_seen ? ball_x_cm * 0.6f : 0.0f));
        t.target_x_cm = clamp_x;
        t.target_y_cm = (g_formation == VyuhaFormation::KURMA) ? -72.0f : -66.0f;
        t.target_yaw_deg = 0.0f;
        t.allow_kick = (ball_seen && ball_y_cm < -45.0f);
    } else if (g_my_role == VyuhaRole::YODDHA) {
        // Direct attack on ball aligned to opponent goal (+90 cm Y)
        t.target_x_cm = ball_seen ? ball_x_cm : 0.0f;
        t.target_y_cm = ball_seen ? (ball_y_cm - 12.0f) : 0.0f;
        t.target_yaw_deg = 0.0f;
        t.allow_kick = ball_seen;
    } else {
        // SUTRADHARA: formation-dependent flanking/support positioning
        if (g_formation == VyuhaFormation::GARUDA) {
            float wing_side = (ball_x_cm >= 0.0f) ? -42.0f : 42.0f;
            t.target_x_cm = wing_side;
            t.target_y_cm = fminf(55.0f, ball_y_cm + 10.0f);
        } else if (g_formation == VyuhaFormation::KURMA) {
            t.target_x_cm = (ball_x_cm >= 0.0f) ? -22.0f : 22.0f;
            t.target_y_cm = -42.0f;
        } else { // CHAKRA
            t.target_x_cm = -ball_x_cm * 0.7f;
            t.target_y_cm = fmaxf(-35.0f, ball_y_cm - 28.0f);
        }
        t.target_yaw_deg = 0.0f;
        t.allow_kick = false;
    }
    return t;
}
