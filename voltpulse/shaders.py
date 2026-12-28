"""GLSL 3.30 energy scene and compositing shaders."""

_QUAD_POSITION = b"""
    uv = vec2(gl_VertexID & 1, gl_VertexID >> 1);
    vec2 position = bounds.xy + uv * bounds.zw;
    gl_Position = vec4(position.x * 2.0 - 1.0, 1.0 - position.y * 2.0, 0.0, 1.0);
}
"""

QUAD_VERTEX = b"""#version 330 core
uniform vec4 bounds;
out vec2 uv;

void main() {
""" + _QUAD_POSITION

# Keep these per-frame values in GLSL so rounding and phase wrap follow the
# fragment math. Four vertices share the work across the entire viewport.
ENERGY_VERTEX = b"""#version 330 core
uniform vec4 bounds;
uniform float seconds;
uniform int theme;
uniform vec4 drops[7];
out vec2 uv;
flat out vec4 ring_clock;
flat out vec4 conduit_clock;
flat out vec4 drop_bounds;

void main() {
    float phase = fract(seconds * 7.0 / 2.12);
    float impact = sin(phase * 12.0) * exp2(-7.36 * phase);
    ring_clock.x = impact;
    conduit_clock.x = smoothstep(0.0, 0.40, seconds);
    for (int i = 0; i < 3; ++i) {
        float lane = float(i);
        ring_clock[i + 1] = theme == 2 ? 0.0 : sin(seconds * 1.9 - lane * 0.6) * 1.55 + impact;
        conduit_clock[i + 1] = fract(seconds * (0.84 + 0.053 * lane) + lane * 0.23 + 0.19);
    }
    drop_bounds = vec4(1e10, 1e10, -1e10, -1e10);
    if (theme != 2) {
        for (int i = 0; i < 7; ++i) {
            vec2 r_min = drops[i].z * vec2(10.5, 10.5) + vec2(0.01);
            vec2 r_max = drops[i].z * vec2(10.5, 16.5) + vec2(0.01);
            drop_bounds.xy = min(drop_bounds.xy, drops[i].xy - r_min);
            drop_bounds.zw = max(drop_bounds.zw, drops[i].xy + r_max);
        }
    }
""" + _QUAD_POSITION

TEXTURE_FRAGMENT = b"""#version 330 core
uniform sampler2D layer;
uniform float opacity;
uniform int flip_y;
in vec2 uv;
out vec4 color;

void main() {
    float y = flip_y == 0 ? uv.y : 1.0 - uv.y;
    color = texture(layer, vec2(uv.x, y)) * opacity;
}
"""

ENERGY_FRAGMENT = b"""#version 330 core
uniform vec2 raster_size;
uniform vec2 layout_size;
uniform float seconds;
uniform float opacity;
uniform float transition;
uniform float swell;
uniform int theme;
uniform vec4 drops[7];
flat in vec4 ring_clock;
flat in vec4 conduit_clock;
flat in vec4 drop_bounds;
in vec2 uv;
out vec4 color;

const float PI = 3.14159265;
const float RING = 211.0;

float gaussian(float distance, float sigma) {
    float q = distance / sigma;
    return exp2(-0.72135 * q * q);
}

float ink(float distance, float width, float aa) {
    return 1.0 - smoothstep(-aa, aa, abs(distance) - width);
}

float hash21(vec2 cell) {
    vec3 p = fract(cell.xyx * 0.1031);
    p += dot(p, p.yzx + 33.33);
    return fract((p.x + p.y) * p.z);
}

float smooth_min(float a, float b, float radius) {
    float blend = max(radius - abs(a - b), 0.0) / radius;
    return min(a, b) - 0.25 * radius * blend * blend;
}

float angle_distance(float angle, float center) {
    return abs(mod(angle - center + PI, 2.0 * PI) - PI);
}

vec3 stardust(vec2 p, vec3 low, vec3 ice, float aa) {
    vec2 field = p * vec2(0.73, 1.12);
    float field_distance_sq = dot(field, field);
    if (field_distance_sq > 751.0 * 751.0) {
        return vec3(0.0);
    }
    // One star per cell, with a margin so moving it cannot expose a tile edge.
    vec2 grid = (p + vec2(91.0, 26.0)) / 61.0;
    vec2 cell = floor(grid);
    float id = hash21(cell);
    vec2 center = 0.20 + 0.60 * vec2(hash21(cell + 7.1), hash21(cell - 11.5));
    float radius = mix(0.43, 1.45, id);
    // Include the full motion, antialias fringe, and seven glow sigmas.
    // Beyond this margin the contribution is below 8-bit quantization.
    vec2 delta = max(vec2(0.0), abs(fract(grid) - center) * 61.0 - 0.035 * 61.0);
    float reach = max(radius + aa, 7.0 * 1.8 * radius);
    if (dot(delta, delta) > reach * reach) {
        return vec3(0.0);
    }
    center += 0.035 * vec2(sin(seconds * 0.35 + id * 19.0), cos(seconds * 0.47 + id * 21.0));
    float distance = length((fract(grid) - center) * 61.0);
    float envelope = 1.0 - smoothstep(290.0, 750.0, sqrt(field_distance_sq));
    float flicker = 0.52 + 0.48 * sin(id * 87.0 + seconds * (0.8 + id));
    return mix(low, ice, id) * envelope * (0.11 + 0.19 * flicker)
        * (ink(distance, radius, aa) + 0.16 * gaussian(distance, 1.8 * radius));
}

vec3 ring_light(vec2 p, vec3 low, vec3 high, vec3 middle, vec3 ice, float aa) {
    vec2 q = p / swell;
    float r_sq = dot(q, q);
    if (r_sq < 99.9 * 99.9 || r_sq > 322.1 * 322.1) {
        return vec3(0.0);
    }
    float r = sqrt(r_sq);
    if (abs(r - RING) > 111.0) {
        return vec3(0.0);
    }

    float angle = atan(q.y, q.x);
    float impact = ring_clock.x;
    float radius = RING;
    bool emerald = theme == 1;
    bool nebula = theme == 2;
    if (!nebula) {
        float t = seconds;
        if (emerald) {
            radius += 8.3 * sin(2.0 * angle + 1.25 * t + 0.9)
                    + 6.2 * sin(3.0 * angle - 1.60 * t + 0.5)
                    + 4.5 * sin(4.0 * angle + 2.00 * t - 0.6)
                    + 2.7 * sin(5.0 * angle - 2.75 * t + 1.2);
        } else {
            radius += 6.4 * sin(2.0 * angle + 1.7 * t + 0.3)
                    + 4.7 * sin(3.0 * angle - 1.9 * t + 0.5)
                    + 3.1 * sin(4.0 * angle + 2.6 * t - 0.2)
                    + 1.7 * sin(5.0 * angle - 2.9 * t + 1.0);
        }
        radius += (emerald ? 12.0 : 7.8) * impact * gaussian(angle - 0.5 * PI, 0.29);
    }

    float d = r - radius;
    float coverage = aa / swell;
    vec3 light = vec3(0.0);
    if (abs(d) < 78.0) {
        float diagonal = clamp(0.5 + dot(q, vec2(0.48, 0.41)) / 250.0, 0.0, 1.0);
        vec3 tint = nebula
            ? mix(mix(low, middle, smoothstep(0.18, 0.68, diagonal)), high, smoothstep(0.61, 1.0, diagonal))
            : mix(mix(high, low, smoothstep(0.02, 0.34, diagonal)), middle, smoothstep(0.37, 0.90, diagonal));
        float diffuse = gaussian(d, nebula ? 28.0 : 21.0);
        light = (0.08 + 0.09 * diagonal) * diffuse * mix(tint, middle, 0.52);
        if (abs(d) < 36.0) {
            light += tint * (0.22 * gaussian(d, nebula ? 11.0 : 7.3));
            float core = emerald ? 3.6 : (nebula ? 3.0 : 1.7);
            light += 0.85 * tint * ink(d, core, coverage);
            light += 0.15 * mix(tint, ice, 0.62) * ink(d + 0.28 * core, 0.52, coverage);

            float direction = seconds * (nebula ? 2.28 : (emerald ? 1.36 : 1.88));
            float trail_a = mod(direction - angle, 2.0 * PI);
            float trail_b = mod(direction + PI - angle, 2.0 * PI);
            float tail = max(exp2(-7.5 * trail_a), 0.72 * exp2(-7.5 * trail_b));
            float head = gaussian(min(angle_distance(angle, direction),
                                      angle_distance(angle, direction + PI)), 0.057);
            light += ice * (0.67 * tail * ink(d, core * 0.76 + tail * 0.5, coverage)
                             + 0.21 * head * gaussian(d, 9.0));
            if (emerald) {
                float ridge = 0.24 + 0.38 * pow(0.5 + 0.5 * sin(4.0 * angle + 1.7 * seconds), 2.0);
                light += mix(low, ice, 0.52) * ridge * ink(d + 5.0, 0.9 + ridge, coverage);
            }
        }
    }
    if (emerald) {
        float echo = r - RING - 25.0 - 4.4 * impact;
        if (abs(echo) < 6.0) {
            light += high * gaussian(echo, 0.78) * 0.12 * smoothstep(-0.15, 0.40, q.y / RING);
        }
    } else if (r > RING + 6.0) {
        for (int i = 0; i < 3; ++i) {
            float lane = float(i);
            float spacing = i == 0 ? 18.0 : (i == 1 ? (nebula ? 33.0 : 31.0) : (nebula ? 50.0 : 47.0));
            float orbit = r - RING - spacing - ring_clock[i + 1];
            if (abs(orbit) > 12.0) {
                continue;
            }
            float orbit_head = seconds * 0.34 - lane * 0.42;
            float glint = 0.15 + 0.59 * gaussian(angle_distance(angle, orbit_head - 1.08), 0.37)
                                + 0.32 * gaussian(angle_distance(angle, orbit_head + 1.86), 0.26);
            light += mix(middle, ice, 0.29) * (1.0 - lane * 0.16)
                          * (glint * 0.6 * ink(orbit, 0.46, coverage) + 0.045 * gaussian(orbit, 2.4));
        }
    }
    return light;
}

vec3 conduits(vec2 p, float floor_y, vec3 low, vec3 high, vec3 middle, vec3 ice, float aa) {
    float x = abs(p.x);
    if (p.y < 125.0 || x > 257.0 || theme == 1) {
        return vec3(0.0);
    }

    float arrival = conduit_clock.x;
    vec3 light = vec3(0.0);
    for (int i = 0; i < 3; ++i) {
        float lane = float(i);
        float r = RING + (i == 0 ? 18.0 : (i == 1 ? 32.0 : 49.0));
        float length_y = floor_y + 10.0 - 0.6 * r;
        float f = (floor_y + 10.0 - p.y) / length_y;
        if (f > 1.03 || f > arrival + 0.018) {
            continue;
        }

        // A cubic x(y) is vertical at its root and tangent to its circular orbit at the join.
        float t = clamp(f, 0.0, 1.0);
        float start = 24.0 + 22.0 * lane;
        float travel = 0.8 * r - start;
        float tangent = length_y * 0.75;
        float curve = start + (3.0 * travel - tangent) * t * t + (tangent - 2.0 * travel) * t * t * t;
        float slope = (2.0 * (3.0 * travel - tangent) * t + 3.0 * (tangent - 2.0 * travel) * t * t) / length_y;
        float d = (x - curve) * inversesqrt(1.0 + slope * slope);
        if (abs(d) > max(1.34 + aa, 26.0)) {
            continue;
        }
        float join = 1.0 - smoothstep(1.0 - 0.012, 1.018, f);
        float tip = 1.0 - smoothstep(arrival - 0.012, arrival + 0.012, f);
        vec3 tint = mix(mix(high, middle, smoothstep(0.08, 0.53, t)), low, smoothstep(0.45, 1.0, t));
        float phase = conduit_clock[i + 1];
        float wave_a = fract(phase - t + 1.0);
        float wave_b = fract(phase - t + 0.52);
        float beam = max(exp2(-26.0 * wave_a), 0.62 * exp2(-20.0 * wave_b));
        light += join * tip * (tint * (0.29 * ink(d, 0.63, aa) + 0.09 * gaussian(d, 3.0))
                        + ice * beam * (0.81 * ink(d, 1.34, aa) + 0.23 * gaussian(d, 5.8)));
    }
    if (p.y > 246.0 && x < 44.0) {
        float f = (floor_y - p.y) / (floor_y - 246.0);
        float phase = fract(seconds * (theme == 2 ? 1.27 : 1.03));
        float beam = exp2(-19.0 * fract(phase - f + 1.0));
        float fade = (1.0 - smoothstep(0.69, 1.02, f))
                      * (1.0 - smoothstep(arrival - 0.025, arrival + 0.02, f));
        light += fade * mix(high, ice, beam)
                  * ((0.14 + 0.67 * beam) * ink(x, 0.75 + 0.8 * beam, aa)
                     + (0.04 + 0.28 * beam) * gaussian(x, 8.0));
    }
    return light;
}

vec3 fluid(vec2 p, float floor_y, float half_width, vec3 low, vec3 high, vec3 ice, float aa) {
    if (theme == 2 || p.y < 181.0) {
        return vec3(0.0);
    }
    bool emerald = theme == 1;
    float span = min(half_width * 0.98, emerald ? 528.0 : 245.0);
    float x = abs(p.x);
    bool near_drops = x < (emerald ? 240.0 : 175.0)
        && all(greaterThanEqual(p, drop_bounds.xy)) && all(lessThanEqual(p, drop_bounds.zw));
    bool near_pool = p.y > floor_y - (emerald ? 130.0 : 75.0) && x < span * 1.29;
    float depth = emerald ? 62.0 : 29.0;
    if (!near_drops && !near_pool) {
        float flat_water = floor_y - p.y;
        if (x > span) {
            if (flat_water >= aa) {
                return vec3(0.0);
            }
            // The bottom contact line still has subpixel coverage outside the pool.
            return 0.52 * low * (1.0 - smoothstep(-aa, aa, flat_water))
                * smoothstep(-0.1, 1.9, flat_water) * smoothstep(0.0, 0.33, seconds);
        }
        if (flat_water >= depth + 11.8 + aa) {
            return vec3(0.0);
        }
    }
    float envelope = 0.0;
    float wave_phase = 0.0;
    float wave = 0.0;
    float crest = floor_y;
    if (near_pool) {
        float f = clamp(0.5 + p.x / (2.0 * span), 0.0, 1.0);
        envelope = pow(max(0.0, sin(PI * f)), 1.65);
        wave_phase = f * 20.0 - seconds * 2.7;
        wave = sin(wave_phase);
        crest = floor_y - (depth - 7.6 * wave
                                 - 4.2 * cos(f * 13.0 + seconds * 1.7)) * envelope;
    }
    float water_distance = crest - p.y;
    float liquid = water_distance;
    float droplet_luma = 0.0;
    float rim = 0.0;
    if (near_drops) {
        float lower_ring = abs(length(p) - RING) - 1.2;
        for (int i = 0; i < 7; ++i) {
            vec4 drop = drops[i];
            vec2 q = p - drop.xy;
            if (q.y > 16.5 * drop.z || q.y < -10.5 * drop.z || abs(q.x) > 10.5 * drop.z) {
                continue;
            }
            // The descending wake lengthens while the drop rises and contracts.
            float stretch = q.y > 0.0 ? 2.35 : 1.29;
            vec2 ellipse = vec2(q.x, q.y / stretch);
            float distance = length(ellipse) - drop.z;
            liquid = smooth_min(liquid, distance + (1.0 - drop.w) * drop.z * 2.0, drop.z * 1.7);
            // A second smooth union catches the drop where it reaches the lower edge of the ring.
            float joining = (1.0 - smoothstep(203.0, 244.0, drop.y));
            float bridge = min(distance, lower_ring)
                         - smooth_min(distance, lower_ring, drop.z * 2.2);
            droplet_luma += drop.w * (0.38 * gaussian(distance, 2.8 * drop.z)
                              + 0.50 * joining * bridge / drop.z);
            rim += drop.w * 0.64 * gaussian(length(q - vec2(-0.27, -0.52) * drop.z), drop.z * 0.43);
        }
    }
    float arrival = smoothstep(0.0, 0.33, seconds);
    vec3 light = high * droplet_luma * 0.71 + ice * rim;
    light += 0.52 * low * (1.0 - smoothstep(-aa, aa, liquid)) * smoothstep(-0.1, 1.9, water_distance);

    if (near_pool) {
        float under_water = (1.0 - smoothstep(-aa, aa, water_distance)) * envelope;
        float edge = envelope * (0.38 * ink(liquid, 0.65, aa) + 0.16 * gaussian(liquid, 3.6));
        float fill = under_water * (0.10 + 0.12 * gaussian(water_distance, 15.0));
        for (int i = 1; i < 3; ++i) {
            float layer = float(i);
            float surface_y = crest + envelope * (layer * 12.0
                             + 7.6 * (sin(wave_phase + layer * 1.8) - wave));
            edge += envelope * (0.21 - 0.052 * layer) * ink(p.y - surface_y, 0.53, aa);
        }
        light += high * gaussian(p.x, span * 0.46) * gaussian(p.y - floor_y, depth * 0.9) * 0.13;
        light += ice * edge + low * fill;
    }
    return light * arrival;
}

void main() {
    float scale = min(layout_size.x / 740.0, layout_size.y / 1080.0);
    vec2 p = (uv - vec2(0.50, 0.418)) * layout_size / scale;
    float floor_y = 0.582 * layout_size.y / scale;
    float aa = 0.78 * max(layout_size.x / raster_size.x, layout_size.y / raster_size.y) / scale;
    vec3 edge = vec3(0.009, 0.010, 0.027);
    vec3 air = vec3(0.025, 0.043, 0.090);
    vec3 low = vec3(0.060, 0.930, 0.780);
    vec3 high = vec3(0.250, 0.890, 1.000);
    vec3 middle = vec3(0.340, 0.340, 0.980);
    vec3 ice = vec3(0.700, 0.710, 1.000);
    if (theme == 1) {
        edge = vec3(0.004, 0.009, 0.007);
        air = vec3(0.009, 0.040, 0.027);
        low = vec3(0.000, 1.000, 0.165);
        high = vec3(0.118, 0.961, 0.416);
        middle = vec3(0.008, 0.620, 0.290);
        ice = vec3(0.620, 1.000, 0.760);
    } else if (theme == 2) {
        edge = vec3(0.0196, 0.0157, 0.0549);
        air = vec3(0.039, 0.032, 0.110);
        low = vec3(0.220, 0.482, 1.000);
        high = vec3(0.910, 0.475, 0.976);
        middle = vec3(0.576, 0.200, 0.918);
        ice = vec3(0.590, 0.720, 1.000);
    }

    edge *= 1.0 - smoothstep(0.92, 1.0, opacity);
    float vignette = smoothstep(65.0, 660.0, length((p - vec2(0.0, 25.0)) * vec2(0.725, 1.0)));
    float noise = (hash21(floor(gl_FragCoord.xy)) - 0.5) / 255.0;
    vec3 background = max(vec3(0.0), mix(air, edge, vignette) + noise);
    if (abs(p.x) > 1030.0 || p.y < -672.0) {
        if (theme != 2 && p.y >= 181.0 && floor_y - p.y < aa) {
            vec3 line = fluid(p, floor_y, layout_size.x / (2.0 * scale), low, high, ice, aa);
            float alpha = clamp(opacity + max(line.r, max(line.g, line.b)), 0.0, 1.0);
            color = transition * vec4(clamp(background * opacity + line, 0.0, alpha), alpha);
        } else {
            color = transition * vec4(clamp(background * opacity, 0.0, opacity), opacity);
        }
        return;
    }
    vec3 light = ring_light(p, low, high, middle, ice, aa)
               + conduits(p, floor_y, low, high, middle, ice, aa)
               + fluid(p, floor_y, layout_size.x / (2.0 * scale), low, high, ice, aa)
               + stardust(p, middle, ice, aa) * (theme == 1 ? 0.62 : 1.0);
    float alpha = clamp(opacity + max(light.r, max(light.g, light.b)), 0.0, 1.0);
    color = transition * vec4(clamp(background * opacity + light, 0.0, alpha), alpha);
}
"""
