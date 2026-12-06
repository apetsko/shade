// =====================================================================
//  Корпус-«галька» для контроллера гирлянды (Li-Po + Pro Mini + TP4056 + TTP223)
//  OpenSCAD, все размеры в мм. 3 детали: base (основание), shelf (защитная
//  полка), lid (крышка). Печать БЕЗ поддержек.
//
//  Экспорт (CLI):
//    openscad -D 'part="base"'  -o base.stl  pebble_controller.scad
//    openscad -D 'part="shelf"' -o shelf.stl pebble_controller.scad
//    openscad -D 'part="lid"'   -o lid.stl   pebble_controller.scad
//  Просмотр: part="assembly" или part="exploded".
//
//  Ориентация деталей в STL уже печатная:
//    base  — дном на стол; shelf — плоско; lid — ПЕРЕВЁРНУТА (верх на столе).
//
//  Сборка (снизу вверх): base -> батарея в отсек -> shelf -> электроника на
//  полку -> lid -> 4 винта M3 снизу (потай/цековка в дне).
// =====================================================================

part = "assembly";   // base | shelf | lid | assembly | exploded
$fn  = 48;

// ---------------- габариты корпуса ----------------
L  = 118;      // длина
W  = 93;       // ширина
H  = 29;       // полная высота
Hb = 23;       // высота стыка основание/крышка (все порты ниже)
R  = 26;       // радиус скругления углов в плане
bot_ch = 2.8;  // фаска дна 45° (печать без поддержек)
top_ch = 6;    // скос крышки 45° (Hb..H) — максимум по высоте 6 мм

t_w      = 2.6;   // толщина стенок
floor_t  = 2.4;   // сплошное дно (>= 2.2)
ledge_w  = 1.8;   // уступ под полку по периметру
shelf_t  = 1.8;   // защитная полка (1.6–2)
lid_top_t= 2.0;   // потолок крышки
gap      = 0.25;  // зазор на стыках (шип/паз крышки)
shelf_gap= 0.30;  // зазор полки по периметру
tongue_h = 2.5;   // высота шипа крышки
rab_out  = 1.3;   // внешняя «половина» стенки, остаётся наверху основания

// ---------------- батарея ----------------
bat      = [85, 65, 7];
bat_gap_xy = 1.5;           // суммарный зазор по длине/ширине (по 0.75 с каждой стороны)
bat_gap_z  = 1.2;           // по высоте (пенка/скотч/расширение)
pk       = [bat[0]+bat_gap_xy, bat[1]+bat_gap_xy, bat[2]+bat_gap_z];
pk_r     = 4;               // скругление внутренних углов отсека
ring_t   = 1.6;             // стенка отсека
pk_cx    = 0;
pk_cy    = -3.5;            // смещение отсека к переднему краю (сзади место под выводы)

z_shelf_bot = floor_t + pk[2];      // 10.6
z_shelf_top = z_shelf_bot + shelf_t; // 12.4

// ---------------- винты M3 (СТРОГО снаружи отсека) ----------------
post_r   = 3.3;
post_pts = [[49,30],[-49,30],[49,-30],[-49,-30]];
screw_clear = 3.4;
cb_d = 6.2;  cb_depth = 2.2;       // цековка под головку (низкопрофильная/цилиндр)
pilot_d  = 2.6;  pilot_depth = 8.5; // отверстие под саморез M3 в бобышке крышки
boss_gap = 0.3;                     // зазор бобышка/стойка

// ---------------- компоненты на полке ----------------
// TP4056 (USB-C): 28 x 17.5 x 4.5
tp_w = 17.5; tp_l = 28; tp_cx = -23;
usb_z = z_shelf_top + 2.9;          // центр порта USB-C по высоте
usb_win = [9.6, 3.9];
usb_rec = [12.2, 5.8]; usb_rec_depth = 1.0;
led_dx = 10.5;  led_d = 2;          // отверстие LED рядом с USB (подогнать по плате)

// Pro Mini 35 x 20 (+ высота ~10)
pm_size = [35.4, 20.4]; pm_cx = 9; pm_cy = -8;

// Ползунковый выключатель
sw_x = 2; sw_z = 17.5;
sw_flange = [20.4, 5.4]; sw_rec = 0.8;     // фланец 20x5, утопление 0.8
sw_hole_dx = 7.5;                          // 15 мм между центрами
sw_body = [12.4, 3.8];                     // окно под корпус (ПРОВЕРИТЬ по факту)
pad_t = 2.4; pad_w = 21;                   // накладка на внутр. стороне для винтов M2

// Кабель гирлянды Ø3
cab_x = 24; cab_d = 3.4; cab_z = 21.2;

// TTP223 (15 x 10 x 2–3) в крышке
sens = [15.4, 10.4]; sens_wall = 1.0; sens_x = 0; sens_y = 0;
mark_depth = 0.4;

// Выводы батареи через полку
wslot_x = -49.5; wslot_y = 17; wslot_w = 4.6; wslot_len = 6;

// =====================================================================
//  2D / базовые формы
// =====================================================================
module rr(l, w, r) { offset(r = r) square([l - 2*r, w - 2*r], center = true); }
module rin(i)      { rr(L - 2*i, W - 2*i, max(R - i, 1)); }
module slab(z, i, h = 0.01) { translate([0,0,z]) linear_extrude(h) rin(i); }

module base_outer() { hull() { slab(0, bot_ch); slab(bot_ch, 0); slab(Hb - 0.01, 0); } }
module lid_env(m = 0) { hull() { slab(Hb - 0.01, m); slab(H - 0.01, top_ch + m); } }
module lid_outer()  { lid_env(0); }
module lid_cavity() {
    translate([0,0,Hb - 1]) linear_extrude(1.01) rin(t_w);
    hull() { slab(Hb - 0.01, t_w);
             slab(H - lid_top_t, t_w + (H - lid_top_t - Hb)); }
}

// вырез в задней стенке (по Y) с фаской сверху 45° -> без мостов > ~7 мм
module back_cut(x, z, w, h, ch, y0, y1) {
    translate([x, y1, z]) rotate([90,0,0]) linear_extrude(y1 - y0)
    polygon([[-w/2,-h/2],[w/2,-h/2],[w/2,h/2-ch],[w/2-ch,h/2],
             [-w/2+ch,h/2],[-w/2,h/2-ch]]);
}

// =====================================================================
//  ОСНОВАНИЕ
// =====================================================================
module battery_ring() {
    difference() {
        translate([pk_cx, pk_cy, floor_t - 0.01])
            linear_extrude(z_shelf_bot - floor_t + 0.01)
                rr(pk[0] + 2*ring_t, pk[1] + 2*ring_t, pk_r + ring_t);
        translate([pk_cx, pk_cy, floor_t])
            linear_extrude(pk[2] + 1) rr(pk[0], pk[1], pk_r);
        // открытая сверху прорезь для выводов батареи (левая сторона)
        translate([pk_cx - pk[0]/2 - ring_t - 0.5, wslot_y - 6, 6])
            cube([ring_t + 1.5, 12, 10]);
    }
}

module base() {
    difference() {
        union() {
            difference() {
                base_outer();
                // нижняя полость (с уступом)
                translate([0,0,floor_t]) linear_extrude(z_shelf_bot - floor_t + 0.01) rin(t_w + ledge_w);
                // верхняя полость
                translate([0,0,z_shelf_bot]) linear_extrude(Hb - tongue_h - z_shelf_bot + 0.01) rin(t_w);
                // фальц под шип крышки
                translate([0,0,Hb - tongue_h]) linear_extrude(tongue_h + 1) rin(rab_out);
            }
            battery_ring();
            // винтовые стойки (снаружи периметра отсека)
            for (p = post_pts)
                translate([p[0], p[1], floor_t - 0.01]) cylinder(r = post_r, h = z_shelf_top - floor_t + 0.01);
            // накладка под выключатель (изнутри задней стенки)
            translate([sw_x - pad_w/2, W/2 - t_w - pad_t, z_shelf_bot])
                cube([pad_w, pad_t + 0.5, Hb - tongue_h - z_shelf_bot]);
        }
        // отверстия под винты M3 снизу: цековка + сквозное
        for (p = post_pts) {
            translate([p[0], p[1], -1]) cylinder(d = screw_clear, h = z_shelf_top + 2);
            translate([p[0], p[1], -1]) cylinder(d = cb_d, h = cb_depth + 1);
        }
        // USB-C окно + наружное углубление
        back_cut(tp_cx, usb_z, usb_win[0], usb_win[1], 1.4, W/2 - t_w - 1, W/2 + 1);
        back_cut(tp_cx, usb_z, usb_rec[0], usb_rec[1], 1.5, W/2 - usb_rec_depth, W/2 + 1);
        // LED
        translate([tp_cx + led_dx, W/2 + 1, usb_z]) rotate([90,0,0]) cylinder(d = led_d, h = t_w + 3);
        // выключатель: окно под корпус, углубление под фланец, пилот под M2
        back_cut(sw_x, sw_z, sw_body[0], sw_body[1], 1.2, W/2 - t_w - pad_t - 1, W/2 + 1);
        translate([sw_x - sw_flange[0]/2, W/2 - sw_rec, sw_z - sw_flange[1]/2])
            cube([sw_flange[0], sw_rec + 1, sw_flange[1]]);
        for (s = [-1, 1])
            translate([sw_x + s*sw_hole_dx, W/2 - sw_rec + 0.01, sw_z])
                rotate([90,0,0]) cylinder(d = 1.8, h = 3.2);
        // U-образный паз под кабель на линии стыка (открыт кверху)
        translate([cab_x, W/2 + 1, cab_z]) rotate([90,0,0]) linear_extrude(t_w + 2)
            hull() { circle(d = cab_d);
                     translate([0, Hb - cab_z + 1]) square([cab_d, 0.01], center = true); }
    }
}

// =====================================================================
//  ЗАЩИТНАЯ ПОЛКА (локальный Z=0 — низ полки)
// =====================================================================
module corner_frame(sx, sy, h = 2.2, t = 1.2, arm = 6) {
    linear_extrude(h) difference() {
        square([sx + 2*t, sy + 2*t], center = true);
        square([sx, sy], center = true);
        square([sx + 2*t + 1, sy - 2*arm], center = true);
        square([sx - 2*arm, sy + 2*t + 1], center = true);
    }
}

module shelf() {
    yb = W/2 - t_w - 0.3;     // задняя граница платы TP4056
    y0 = yb - tp_l;
    tpw = tp_w + 0.4;
    union() {
        linear_extrude(shelf_t) difference() {
            rin(t_w + shelf_gap);
            // вырезы под стойки (угол убран целиком — нет хрупких «усов»)
            for (p = post_pts) hull() {
                translate(p) circle(r = post_r + 0.3);
                translate(p * 1.6) circle(r = post_r + 0.3);
            }
            // скруглённый паз под провода батареи
            hull() {
                translate([wslot_x, wslot_y - wslot_len/2]) circle(d = wslot_w);
                translate([wslot_x, wslot_y + wslot_len/2]) circle(d = wslot_w);
            }
            // обход накладки выключателя
            translate([sw_x - pad_w/2 - 0.3, W/2 - t_w - pad_t - 0.3]) square([pad_w + 0.6, 20]);
        }
        translate([0, 0, shelf_t - 0.01]) {
            // гнездо Pro Mini
            translate([pm_cx, pm_cy, 0]) corner_frame(pm_size[0], pm_size[1]);
            // гнездо TP4056: боковые рёбра + задний упор
            for (s = [-1, 1])
                translate([tp_cx + s*(tpw/2 + 0.6) - 0.6, y0, 0]) cube([1.2, tp_l - 4, 2.0]);
            translate([tp_cx - tpw/2 - 1.2, y0 - 1.5, 0]) cube([tpw + 2.4, 1.5, 3.2]);
            // два столбика-«змейка» для разгрузки кабеля
            translate([cab_x - 4.5, W/2 - t_w - 4.5, 0]) cylinder(d = 4.2, h = 9);
            translate([cab_x + 4.5, W/2 - t_w - 9.5, 0]) cylinder(d = 4.2, h = 9);
        }
    }
}

// =====================================================================
//  КРЫШКА (в сборочных координатах; для печати переворачивается)
// =====================================================================
module lid() {
    z_b0 = z_shelf_top + boss_gap;
    difference() {
        union() {
            difference() { lid_outer(); lid_cavity(); }
            // шип-центровка
            difference() {
                translate([0,0,Hb - tongue_h]) linear_extrude(tongue_h + 0.01)
                    difference() { rin(rab_out + gap); rin(t_w); }
                translate([cab_x - 3, W/2 - 8, Hb - tongue_h - 1]) cube([6, 10, tongue_h + 1]);
            }
            // бобышки под винты (обрезаны по внутренней форме корпуса)
            for (p = post_pts)
                intersection() {
                    translate([p[0], p[1], z_b0]) cylinder(r = post_r, h = H - lid_top_t + 0.4 - z_b0);
                    union() {
                        translate([0,0,z_b0 - 0.01]) linear_extrude(Hb - z_b0 + 0.02) rin(t_w + 0.3);
                        lid_env(0.9);
                    }
                }
            // рамка-карман TTP223 с потолка
            translate([sens_x, sens_y, H - lid_top_t - 2.4])
                linear_extrude(2.4 + 0.2) rr(sens[0] + 2.4, sens[1] + 2.4, 1.5);
        }
        // отверстия под саморез M3
        for (p = post_pts)
            translate([p[0], p[1], z_b0 - 1]) cylinder(d = pilot_d, h = 1 + pilot_depth);
        // карман сенсора: стенка над сенсором = sens_wall
        translate([sens_x, sens_y, H - lid_top_t - 2.4 - 1])
            linear_extrude(1 + (H - sens_wall) - (H - lid_top_t - 2.4)) rr(sens[0], sens[1], 1);
        // прорезь под 3 провода сенсора
        translate([sens_x + sens[0]/2 - 0.5, sens_y - 3, H - lid_top_t - 2.5]) cube([3, 6, 2.2]);
        // тактильная метка (кольцевая канавка 0.4)
        translate([sens_x, sens_y, H - mark_depth]) difference() {
            cylinder(d = 9, h = 1); translate([0,0,-0.1]) cylinder(d = 7.4, h = 1.2);
        }
        // облегчение стенки крышки под кабель
        translate([cab_x - cab_d/2, W/2 - 6, Hb - 0.1]) cube([cab_d, 8, 1.0]);
    }
}

// =====================================================================
//  Вывод
// =====================================================================
if      (part == "base")  base();
else if (part == "shelf") translate([0,0,-z_shelf_bot]) shelf();
else if (part == "lid")   translate([0,0,H]) rotate([180,0,0]) lid();
else if (part == "assembly") {
    color("#d9d2c5") base();
    color("#7fb069") translate([0,0,z_shelf_bot]) shelf();
    color("#e6b8a2") lid();
}
else if (part == "exploded") {
    color("#d9d2c5") base();
    color("#7fb069") translate([0,0,z_shelf_bot + 25]) shelf();
    color("#e6b8a2") translate([0,0,55]) lid();
}
