// NX_MCP_Loader — NXOpen .NET resident plugin (V2)
// Loaded automatically by NX via a "startup" folder (ufsta/Startup user exit).
// NamedPipe command channel -> thread-safe queue -> SendMessage scheduler on
// the NX main thread executes NXOpen operations. No journal, no Alt+F8, no
// keyboard simulation.
//
// Scheduler: NX's MFC main thread does not pump WinForms messages, so a
// System.Windows.Forms.Timer never fires here. A plain Win32 hidden window
// (NativeWindow) receives our custom message via SendMessage (verified: the NX
// main thread dispatches it synchronously) and runs the NXOpen ops on the NX
// main thread. The pipe/background thread NEVER calls NXOpen directly.
//
// Command protocol (UTF-8 line over named pipe "nx_mcp_loader"):
//   ping
//   nx_status
//   nx_create_part <prt-path>
//   nx_save_part
//   nx_release
//   nx_create_sketch <XY|XZ|YZ|PLANE_n>   (PLANE_n = nx_create_datum_plane 注册的基准面，
//                                          草图局部轴=基准面自身框架， Extrude 缺省沿面法向)
//   nx_sketch_line <sketch_id> <x1> <y1> <x2> <y2>
//   nx_sketch_rectangle <sketch_id> <cx> <cy> <w> <h>
//   nx_sketch_circle <sketch_id> <cx> <cy> <diameter>
//   nx_sketch_arc <sketch_id> <cx> <cy> <radius> <start_deg> <end_deg>
//   nx_finish_sketch <sketch_id>
//   nx_extrude <sketch_id> <distance> [reverse=0|1] [start_offset] [create|subtract] [body_id]
//   nx_hole <body_id> <cx> <cy> <diameter> <depth> [start_offset]
//   nx_edge_blend <body_id> <radius> [edge_indices csv]
//   nx_chamfer <body_id> <offset> [edge_indices csv]
//   nx_unite <target_body_id> <tool_body_ids csv>
//   nx_trim_body <body_id> <PLANE_n> [dir=0|1]
//                                          (修剪体/切料头：切掉工具面法向一侧
//                                           的材料；工具=基准面 PLANE_n（dir=
//                                           相对其框架 Z 轴，dir=0 切正侧/
//                                           1 切负侧，live 钉死）；UF trim
//                                           不收实心工具；无效果=显式报错)
//   nx_split_body <body_id> <PLANE_n>
//                                          (拆分体/拆件：沿基准面一分为二不丢
//                                           料，两半都注册新 BODY_<n>，原 id
//                                           注销；UF 实心刀具是"削交集"模式
//                                           已禁用，去料走 nx_subtract)
//   nx_revolve <sketch_id> <ax> <ay> <bx> <by> <angle> [reverse=0|1]
//   nx_mirror <body_id> <XY|XZ|YZ|PLANE_n> [offset]  (PLANE_n 按基准面自身框架镜像)
//   nx_linear_pattern <body_id> <X|Y|Z> <count> <spacing> [reverse=0|1]
//   nx_fit_view
//   nx_export_step <step-path>
//   nx_mass_properties [density_kg_m3] [accuracy] [per=1]  (体积/表面积/重心/质量，工艺常用；per=1 逐体返回)
//   nx_list_holes [body_id]   (模型侧孔扫描：采样圆柱拟合，解析圆柱面(16)与
//                              参数化拉伸壁(20)统一识别，分类孔/凸台+直径/深度/轴心位置；
//                              孔表 CSV 数据源，绕开 HoleTableBuilder 视图孔对象墙；
//                              锥/倒圆/球自动排除，交叉孔 full_wall=false)
//   nx_list_op_faces [body_id]  (工序面标签扫描：扫注册体所有面的 canonical "OP"
//                              属性（nx_set_attribute OP <n> face=BODY_n:f<i> 打标），
//                              工序简图批量出图 nx_export_op_images 的数据源；
//                              未注册实体体计数提示先跑 nx_list_bodies)
//   nx_probe_face <body_id> <face_index>  (UF 面语义诊断：uvminmax/采样原始输出，
//                              未暴露 MCP，排查 nx_list_holes 拟合问题时用)
//   nx_measure_angle <body_id> <edge1> <edge2>      (两直线边夹角，装夹/工序定位常用)
//   nx_create_section_view <view> <x1> <y1> <x2> <y2> <px> <py> [scale=f] [arrow=dx,dy] [step=dx,dy] [name=t]
//                                                   (简单剖视图，UFUN CreateSimpleSxview，坐标均为图纸坐标；
//                                                    step=剖切线方向 arrow=视向，二者平行则 NX 报零矢量错误)
//   nx_add_section_segment <section_view> <x1> <y1> <x2> <y2>  (向剖切线追加割段=阶梯剖，
//                                                   AskSxlineOfSxview + AddSxlineSxseg，NX 自动生成转折)
//   nx_create_auxiliary_view <parent_view> <face=BODY_n:f<i>|hinge=dx,dy> <px> <py> [scale=f] [name=t] [flip=1] [arrow=dx,dy]
//                                                   (辅助视图，ProjectedViewBuilder + HingeLine.Defined 路线，
//                                                    face=斜面引用出实形；UF AddAuxiliaryView 智能线墙已弃)
//   nx_create_revolved_section <view> <rx> <ry> <x1> <y1> <x2> <y2> <px> <py> [scale=f] [name=t] [type=half]
//                                                   (旋转剖/半剖，SectionViewBuilder.Revolved 路线：旋转点+两腿
//                                                    图纸坐标普通点；UF 升级 Revolved 死锁已绕开)
//   nx_delete_view <view_id>                        (删除图纸视图，GTAC 路线 UF_OBJ_delete_object)
//   nx_list_assembly                                (装配树拍平 -> BOM 行，工艺路线表数据源)
//   nx_set_component_attribute <component> <name> <value...> [save=1]
//                                                   (写子件原型部件属性——BOM/明细表
//                                                    材料图号数据上游；按实例名或部件
//                                                    文件名匹配，歧义拒绝；save=1 同时
//                                                    保存子件 .prt)
//   nx_move_component <component> <dx> <dy> <dz> [rot=9值csv] [save=1]
//                                                   (装配组件重定位：平移矢量+可选
//                                                    增量旋转矩阵（行主序右手正交），
//                                                    读回原点增量自校验；save=1 保存
//                                                    装配)
//   nx_list_component_faces <component>    (组件原型件面清单：f<i> 索引与
//                                           nx_create_constraint 的寻址空间一致)
//   nx_create_constraint <type> <ref1> [ref2] [offset=V] [angle=V] [save=1]
//                                          (装配约束：touch/concentric/fix/
//                                           distance/parallel/perpendicular/
//                                           center12/center22/angle/fit/
//                                           orient_angle/bond；参考=<组件>:f<i>/
//                                           <组件>/BODY_n:f<i>/PLANE_n/AXIS_n；
//                                           NX12 枚举是 Touch 非 TouchAlign；
//                                           求解状态非 Solved 即报错并回删)
//   nx_list_constraints                    (约束清单：c<i> 索引/jid/类型/状态/
//                                           参考读回)
//   nx_delete_constraint <c<i>|jid> [save=1] (删约束+消失读回验证)
//   nx_draw_line <x1> <y1> <x2> <y2>       (图纸原生直线，落当前激活图纸；
//                                           工艺符号/夹紧示意/简图的地基)
//   nx_draw_arc <cx> <cy> <radius> <start_deg> <end_deg>
//                                          (图纸原生圆弧，逆时针角度；整圆用 0 360)
//   nx_delete_drawing_object <tag>         (删自己画的线/弧，类型检查只放 2/3/4)
//   nx_read_annotations                    (枚举全部标注+尺寸：标签、文本、图纸原点、
//                                           精确文本包围盒 AskAnnotationBox——
//                                           标注质量闭环的数据源)
//   nx_read_view_borders                   (图纸尺寸 + 各视图边界矩形（图纸坐标）)
//   nx_move_annotation <tag> <x> <y>       (移动非关联标注到新原点，读回自校验；
//                                           关联原点拒绝——NX 会吸回去)
//   nx_add_component <child_prt> [name=..] [refset=..] [x=..] [y=..] [z=..] [layer=..]
//                                                   (装配添加组件：把已有 prt 加为当前件组件，
//                                                    ComponentAssembly.AddComponent 路线，
//                                                    路径不能含空格)
//   nx_create_id_symbol <type> <x> <y> [size=k] [lower=t] [upper text...]  (球标/ID 符号，
//                                                   装配工艺零件序号气泡，type 见 CreateIdSymbol)
//   nx_create_datum_symbol <letter> <x> <y> [lv=<view> lb=<body> le=<edge> [side=..]]
//                                                   (基准符号 GD&T，GB/T 17851 基准字母框，
//                                                   GdtDatumCollection 路线，坐标为图纸坐标；
//                                                   带可选指引线 lv/lb/le=视图/体/边索引)
//   nx_create_gdt_frame <char> <tol> <x> <y> [d1=A] [d2=B] [d3=C] [shape=...] [mat=...]
//                        [lv=<view> lb=<body> le=<edge> [side=..]]
//                                                   (形位公差框 GD&T，GB/T 1182 特征项目+公差值+
//                                                   基准字母；DraftingFeatureControlFrameBuilder
//                                                   路线，坐标为图纸坐标，中文特征名在 Python 侧映射；
//                                                   带可选指引线指向被测要素边)
//   nx_create_weld_symbol <type> <size> <x> <y> [side=arrow|other|both] [length_pitch=nxp]
//                         [tail=none|tail|box] [contour=..] [finish=..] [std=gb|iso|ansi]
//                                                   (焊接符号 GB/T 324：角焊缝/V形/坡口焊，
//                                                    WeldCollection.CreateLineWeldBuilder 路线，
//                                                    坐标为图纸坐标，中文焊缝名在 Python 侧映射)
//   nx_create_symb_thread <body_id> <cyl_face> <start_face> [internal=0|1] [pitch=..] [angle=..]
//                         [callout=..] [length=..] [hand=rh|lh] [form=..] [method=..]
//                         [ax=..] [ay=..] [az=..] [major_dia=..] [minor_dia=..] [tapped_dia=..]
//                                                   (符号螺纹：圆柱面+起始面，UF_MODL.CreateSymbThread
//                                                    路线，面索引=nx_list_faces 的 0 基下标)
//   nx_create_hole_table <view> <x> <y> [origin=x,y[,z]]
//                                                   (孔表：孔位标注+坐标明细表，
//                                                   钻孔工序常用；视图成员曲线路线
//                                                   自动分类孔圆，origin= 模型坐标
//                                                   基准点（缺省=第一条直成员曲线
//                                                   采样点），x/y 为表格图纸坐标)
//   nx_draw_thread <view> major=<d> minor=<d> len=<L> from=x,y,z [internal] [gap=q]
//                  [taper=<r|1:16>]
//                                                   (符号螺纹图纸侧伪表示 GB/T 4459.1：
//                                                    侧视=牙底细实线对+终止线粗实线，
//                                                    端视=3/4 细实线圆弧；视图成员曲线
//                                                    自动识别圆柱（侧视轮廓对/端视圆），
//                                                    from=螺纹起始端轴上点（模型坐标），
//                                                    不依赖建模螺纹特征——§9 J2 结论；
//                                                    [blind=1 drill=<D>] 盲孔内螺纹：
//                                                    终止线下方画未攻丝孔壁延长+
//                                                    120° 钻尖锥（粗实线），drill=
//                                                    钻孔总深（模型单位，缺省
//                                                    len+0.5*major 攻丝余量惯例）；
//                                                    [label=<text> lx=x ly=y [lfont=f]]
//                                                    螺纹规格标注（注释落图纸 (lx,ly)，
//                                                    单 token 文本，'|' 换行）)
//   nx_refset_add_bodies [name=MODEL] (把全部实体加入指定引用集（缺省新建 MODEL）；
//                                     子件体不在引用集里=装配组件显示为空，
//                                     出图空白——nx_add_component 前对子件调用并保存)
//   nx_create_explosion [name]       (创建爆炸视图状态，装配工艺卡配图；
//                                     部件须为装配体，名字须唯一)
//   nx_explode_component <explosion> <component_name> <dx> <dy> <dz>
//                                    (按平移量爆炸单个组件，4x4 列向量变换；
//                                     返回 NX 存储的平移回显，约定错位当场暴露)
//   nx_unexplode_component <explosion> <component_name>  (还原单组件)
//   nx_list_explosions               (列出当前部件的爆炸状态)
//   nx_export_pdf <path> [ALL|sheet]  (ALL = 全部图纸页导出到一个多页 PDF)
//   nx_export_image <path> [white|original]  (当前图形窗口截图 PNG/JPG/TIFF/GIF/BMP，
//                                     格式随扩展名；白底缺省——着色(nx_set_color)+
//                                     视图调好后截图入工序卡；须先 nx_fit_view)
//   nx_export_iges <path>             (IGES 导出，DexManager.IgesCreator 路线，
//                                      仅供老 CAM/CMM 对接；实体 only)
//   nx_set_color <color> <body_id> [face=0,2,5] [all_faces=1] [reset=1]
//                                    (显示着色：颜色索引 1..216 或颜色名(查 NX 色表)；
//                                     体级/面级 UF_OBJ_set_color，面回读 before/after；
//                                     reset=1 面恢复继承体色。工艺可视化：
//                                     加工面/夹持面着色 + 截图入工序卡)
//   nx_set_layer <body_id|all> <layer>     (把实体移到图层 1..256（毛坯层/成品层
//                                           分层管理）；body_id=会话注册 id 或
//                                           all=全部实体；逐体 before/after 回读)
//   nx_list_layers                         (图层清单：工作层 + 各层状态
//                                           (1=工作 2=可选 3=仅可见 4=不可见)
//                                           + 实体按层分桶，只列有内容/非默认层)
//   nx_set_layer_status <layer> <1..4>     (整层显示控制：4=隐藏/2=可选——毛坯层
//                                           与成品层显示切换的原语；1=设为工作层
//                                           (UF 语义：原工作层自动降为可选)；
//                                           状态名在 Python 侧映射，Loader 只收 1..4)
//   nx_create_datum_plane XY|XZ|YZ [offset=f] [flip=1]
//                                          (固定基准面：平行于基准平面并沿其全局轴
//                                           偏移——XY→z=offset XZ→y=offset YZ→x=offset；
//                                           flip=1 反转法向。装夹/对刀基准、划线基准)
//   nx_create_datum_plane pn <ox> <oy> <oz> <nx> <ny> <nz>
//                                          (点+法向任意基准面，法向自动归一化)
//   nx_create_datum_axis p2 <x1> <y1> <z1> <x2> <y2> <z2>
//                        | od <ox> <oy> <oz> <dx> <dy> <dz>
//                                          (固定基准轴：两点 / 点+方向（自动归一化），
//                                           找正/装夹基准——车削轴线、孔轴线)
//   nx_get_wcs                             (读工作坐标系：原点+三轴方向（绝对坐标
//                                           表达）+可见性；工序坐标系/对刀点读数)
//   nx_set_wcs o <ox> <oy> <oz>            (平移 WCS 保持姿态——对刀点/工序原点)
//   nx_set_wcs om <o..> <xx xy xz yx yy yz zx zy zz>
//                                          (原点+全 3x3 行主序矩阵（行=局部 XYZ 轴），
//                                           右手正交归一才受理)
//   nx_set_wcs oz <o..> <zx zy zz>         (原点+Z 轴（自动归一化），X/Y 稳定
//                                           up 向量 Gram-Schmidt 导出——铣面法向)
//   nx_set_wcs plane PLANE_<n>             (WCS 对齐已注册基准面自身框架)
//   nx_set_wcs axis AXIS_<n> <ox> <oy> <oz>(Z 沿已注册基准轴，原点给定——车削/四轴)
//   nx_set_wcs reset                       (复位绝对坐标系)
//   nx_map_point a2w|w2a <x> <y> <z>       (UF_CSYS_map_point 绝对<->WCS 点换算，
//                                           对刀点坐标计算；往返自校验)
//   nx_create_stock <box|cyl> [body_id] [allow=a] [axis=x|y|z] [dia=d] [len=l] [ra=r] [aa=r]
//                                    (毛坯生成：包络体 bbox 加工余量 box=长方体/cyl=圆柱
//                                     棒料（径向盖 bbox 对角线，dia= 可传标准棒料直径），
//                                     返回毛坯/零件体积与材料利用率，工艺材料定额用)
//   nx_create_table <x> <y> [cw=w] [rh=h] [font=chinesef] [header=1] <cells...>
//                                    (表格注解 UF_TABNOT 路线：cells 行分隔'|'列分隔','
//                                     放最后可含空格；header=1 首行表头；建表后自动剥离
//                                     NX 默认模板格(AskNthRow/Column+Remove)，文本走
//                                     原生 UTF-8 P/Invoke；限制：仅 ASCII 格文可渲染，
//                                     中文存得进但渲染为方块(七轮探针判死全部字体路线，
//                                     见受阻项第 12 节)；孔表/参数表上图纸)
//   nx_build_plate_test           (single-command acceptance part)
//   nx_create_wave_link <src_master> <target> [body_index] [assoc=1] [x=..] [y=..] [z=..]   (WAVE 链接：源件为装配根，目标件作下游组件，固定时间戳记/提取几何，可选摆放偏移)
//   create_block <w> <h> <d>      (kept for backward compatibility)
//
// Responses are one line of JSON: {"ok":true,...} or {"ok":false,"error":"..."}.
//
// The loader stays resident for the whole NX session. nx_release only clears
// the current task state and restores normal NX interaction; it never stops
// the pipe server or unloads the plugin.
using System;
using System.Collections.Concurrent;
using System.Collections.Generic;
using System.Globalization;
using System.IO;
using System.IO.Pipes;
using System.Runtime.InteropServices;
using System.Text;
using System.Threading;
using System.Windows.Forms;
using NXOpen;
using NXOpen.Features;
// ZoneShape/FCF enums share their names with same-named builder properties, so
// in expression contexts the compiler resolves the PROPERTY and fails CS0120.
// Using-aliases resolve in type-only contexts where the nested type wins.
using FcfZoneShape = NXOpen.Annotations.FeatureControlFrameDataBuilder.ToleranceZoneShape;
using FcfMatMod = NXOpen.Annotations.FeatureControlFrameDataBuilder.ToleranceMaterialModifier;
using FcfChar = NXOpen.Annotations.FeatureControlFrameBuilder.FcfCharacteristic;
using NXOpen.GeometricUtilities;
using NXOpen.Drawings;
using NXOpen.Annotations;

public static class NX_MCP_Loader
{
    private const string PipeName = "nx_mcp_loader";
    private const int WmSelfTest = 0x8000 + 1; // WM_APP+1

    private static readonly ConcurrentQueue<string> CmdQueue = new ConcurrentQueue<string>();
    private static readonly ConcurrentQueue<string> RespQueue = new ConcurrentQueue<string>();
    private static NamedPipeServerStream _pipe;
    private static System.Threading.Thread _pipeThread;
    private static TimerWindow _timerWindow;
    private static volatile bool _started;

    // ---- task state ----------------------------------------------------
    private static Session _session;
    private static NXOpen.Part _part;
    private static readonly Dictionary<string, Sketch> _sketches = new Dictionary<string, Sketch>();
    private static readonly Dictionary<string, string> _sketchPlanes = new Dictionary<string, string>();
    private static readonly Dictionary<string, Body> _bodies = new Dictionary<string, Body>();
    private static readonly Dictionary<string, DatumPlane> _planes = new Dictionary<string, DatumPlane>();
    private static readonly Dictionary<string, DatumAxis> _axes = new Dictionary<string, DatumAxis>();
    private static readonly Dictionary<string, Tag> _explosions = new Dictionary<string, Tag>();
    private static int _explosionCounter;
    private static int _sketchCounter;
    private static int _bodyCounter;
    private static int _planeCounter;
    private static int _axisCounter;
    private static string _partPath;

    // Exact frame (origin + orthonormal local axes, Z = plane normal) kept for
    // every datum plane and datum-plane sketch this session created: DatumPlane
    // read-back only exposes Origin/Normal, so without the stored frame a
    // sketch on PLANE_<n> could not reuse the plane's own local axes (and a
    // canonical XY/XZ/YZ fallback would silently misinterpret its (u,v)).
    private sealed class PlaneFrame
    {
        public double[] O = new double[3];
        public double[] X = new double[3];
        public double[] Y = new double[3];
        public double[] Z = new double[3];
        public double[] Ex = new double[3];  // extrude default axis
    }

    private static readonly Dictionary<string, PlaneFrame> _planeFrames = new Dictionary<string, PlaneFrame>();
    private static readonly Dictionary<string, PlaneFrame> _sketchFrames = new Dictionary<string, PlaneFrame>();

    private static PlaneFrame FrameFromMatrix(double[] org, Matrix3x3 m, double[] extrude)
    {
        PlaneFrame f = new PlaneFrame();
        f.O = new double[] { org[0], org[1], org[2] };
        f.X = new double[] { m.Xx, m.Xy, m.Xz };
        f.Y = new double[] { m.Yx, m.Yy, m.Yz };
        f.Z = new double[] { m.Zx, m.Zy, m.Zz };
        f.Ex = (double[])extrude.Clone();
        return f;
    }

    private static string LogPath
    {
        get
        {
            string ws = null;
            try { ws = Environment.GetEnvironmentVariable("NX_MCP_WORKSPACE"); } catch { }
            if (string.IsNullOrEmpty(ws))
            {
                ws = Path.Combine(
                    Environment.GetFolderPath(Environment.SpecialFolder.UserProfile),
                    "NX_MCP_WORKSPACE");
            }
            try { Directory.CreateDirectory(ws); } catch { }
            return Path.Combine(ws, "nx_mcp_loader.log");
        }
    }

    private static void Log(string msg)
    {
        try
        {
            File.AppendAllText(LogPath,
                DateTime.Now.ToString("HH:mm:ss") + " " + msg + Environment.NewLine,
                Encoding.UTF8);
        }
        catch { }
    }

    // ---- JSON helpers --------------------------------------------------
    private static string Esc(string s)
    {
        if (s == null) return "";
        return s.Replace("\\", "\\\\").Replace("\"", "\\\"");
    }

    private static string OkJson(string result)
    {
        return "{\"ok\":true,\"result\":\"" + Esc(result) + "\"}";
    }

    private static string OkJson(string key, string value, string result)
    {
        return "{\"ok\":true,\"" + Esc(key) + "\":\"" + Esc(value) + "\",\"result\":\"" + Esc(result) + "\"}";
    }

    private static string OkJsonList(string key, List<string> values, string result)
    {
        var sb = new StringBuilder();
        sb.Append("{\"ok\":true,\"").Append(Esc(key)).Append("\":[");
        for (int i = 0; i < values.Count; i++)
        {
            if (i > 0) sb.Append(",");
            sb.Append("\"").Append(Esc(values[i])).Append("\"");
        }
        sb.Append("],\"result\":\"").Append(Esc(result)).Append("\"}");
        return sb.ToString();
    }

    private static string ErrJson(string msg)
    {
        return "{\"ok\":false,\"error\":\"" + Esc(msg) + "\"}";
    }

    // ---- NX user exits -------------------------------------------------
    public static int GetUnloadOption(string dummy)
    {
        // AtTermination (UF_UNLOAD_UG_TERMINATE = 3): keep resident for the whole NX session
        return 3;
    }

    public static int Startup()
    {
        if (_started) return 0;
        _started = true;
        try
        {
            Log("Startup() called; thread=" + System.Threading.Thread.CurrentThread.ManagedThreadId +
                " messageLoop=" + Application.MessageLoop);
            _pipeThread = new System.Threading.Thread(PipeLoop) { IsBackground = true };
            _pipeThread.Start();
            _timerWindow = new TimerWindow();
            _timerWindow.Start();
            Log("pipe thread + scheduler window started");
        }
        catch (Exception e)
        {
            Log("Startup ERR: " + e);
        }
        return 0;
    }

    // ---- main-thread scheduler ----------------------------------------
    private sealed class TimerWindow : NativeWindow
    {
        public void Start()
        {
            CreateHandle(new CreateParams());
        }

        protected override void WndProc(ref Message m)
        {
            if (m.Msg == WmSelfTest)
            {
                DrainQueue();
            }
            base.WndProc(ref m);
        }
    }

    private static void DrainQueue()
    {
        string cmd;
        while (CmdQueue.TryDequeue(out cmd))
        {
            try
            {
                string resp = Execute(cmd);
                RespQueue.Enqueue(resp);
                Log("exec ok: " + cmd + " -> " + resp);
            }
            catch (Exception ex)
            {
                RespQueue.Enqueue(ErrJson(ex.Message));
                Log("exec ERR: " + cmd + " -> " + ex);
            }
        }
    }

    [DllImport("user32.dll")]
    private static extern IntPtr SendMessage(IntPtr hWnd, int msg, IntPtr wParam, IntPtr lParam);

    // ---- pipe server loop (background, never calls NXOpen) -------------
    private static void PipeLoop()
    {
        while (true)
        {
            NamedPipeServerStream inst = null;
            try
            {
                inst = new NamedPipeServerStream(
                    PipeName, PipeDirection.InOut, 1,
                    PipeTransmissionMode.Byte, PipeOptions.Asynchronous);
                _pipe = inst;
                inst.WaitForConnection();
                Log("pipe client connected");
                byte[] lineBytes = ReadLineBytes(inst);
                if (lineBytes == null || lineBytes.Length == 0) continue;
                string line = Encoding.UTF8.GetString(lineBytes).Trim();
                if (line.Length == 0) continue;
                CmdQueue.Enqueue(line);
                Log("cmd queued: " + line);
                SendMessage(_timerWindow.Handle, WmSelfTest, IntPtr.Zero, IntPtr.Zero);
                string resp = null;
                DateTime deadline = DateTime.UtcNow.AddSeconds(300);
                while (DateTime.UtcNow < deadline)
                {
                    if (RespQueue.TryDequeue(out resp)) break;
                    System.Threading.Thread.Sleep(50);
                }
                if (resp == null) resp = "{\"ok\":false,\"error\":\"timeout\"}";
                byte[] outBytes = Encoding.UTF8.GetBytes(resp + "\n");
                inst.Write(outBytes, 0, outBytes.Length);
                inst.Flush();
                Log("resp sent: " + resp);
            }
            catch (Exception e)
            {
                Log("pipe ERR: " + e.Message);
                System.Threading.Thread.Sleep(300);
            }
            finally
            {
                try { if (inst != null) inst.Dispose(); } catch { }
                _pipe = null;
            }
        }
    }

    private static byte[] ReadLineBytes(System.IO.Stream s)
    {
        using (var ms = new MemoryStream())
        {
            int b;
            while ((b = s.ReadByte()) >= 0)
            {
                if (b == (byte)'\n') break;
                ms.WriteByte((byte)b);
            }
            return ms.ToArray();
        }
    }

    // ---- command dispatch ----------------------------------------------
    private static string Execute(string cmd)
    {
        string[] parts = cmd.Split(new char[] { ' ' }, StringSplitOptions.RemoveEmptyEntries);
        if (parts.Length == 0) return ErrJson("empty command");
        switch (parts[0])
        {
            case "ping":
                return OkJson("pong");
            case "nx_status":
                return Status();
            case "nx_create_part":
                return CreatePart(parts);
            case "nx_save_part":
                return SavePart();
            case "nx_release":
                return ReleaseTask();
            case "nx_create_sketch":
                return CreateSketch(parts);
            case "nx_sketch_line":
                return SketchLine(parts);
            case "nx_sketch_rectangle":
                return SketchRectangle(parts);
            case "nx_sketch_circle":
                return SketchCircle(parts);
            case "nx_sketch_arc":
                return SketchArc(parts);
            case "nx_finish_sketch":
                return FinishSketch(parts);
            case "nx_extrude":
                return Extrude(parts);
            case "nx_hole":
                return Hole(parts);
            case "nx_counterbore_hole":
                return CounterboreHole(parts);
            case "nx_countersink_hole":
                return CountersinkHole(parts);
            case "nx_shell":
                return Shell(parts);
            case "nx_edge_blend":
                return EdgeBlend(parts);
            case "nx_chamfer":
                return Chamfer(parts);
            case "nx_unite":
                return Unite(parts);
            case "nx_subtract":
                return Subtract(parts);
            case "nx_trim_body":
                return TrimBodyCmd(parts);
            case "nx_split_body":
                return SplitBodyCmd(parts);
            case "nx_revolve":
                return Revolve(parts);
            case "nx_create_sweep":
                return SweepCmd(parts);
            case "nx_create_loft":
                return LoftCmd(parts);
            case "nx_create_slot":
                return CreateSlotCmd(parts);
            case "nx_create_groove":
                return CreateGrooveCmd(parts);
            case "nx_mirror":
                return Mirror(parts);
            case "nx_linear_pattern":
                return LinearPattern(parts);
            case "nx_circular_pattern":
                return CircularPattern(parts);
            case "nx_fit_view":
                return FitView();
            // ---- drafting (2D drawing) ---------------------------------
            // Ported from CAD-Agent-Hub's proven NXOpen sequences; every call
            // below was verified present in the NX 12 NXOpen.xml member list.
            case "nx_create_drawing_sheet":
                return CreateDrawingSheet(parts);
            case "nx_create_explosion":
                return CreateExplosionCmd(parts);
            case "nx_explode_component":
                return ExplodeComponentCmd(parts);
            case "nx_unexplode_component":
                return UnexplodeComponentCmd(parts);
            case "nx_list_explosions":
                return ListExplosionsCmd();
            case "nx_refset_add_bodies":
                return RefsetAddBodies(parts);
            case "nx_create_projected_view":
                return CreateProjectedView(parts);
            case "nx_list_drawing_sheets":
                return ListDrawingSheets(parts);
            case "nx_list_drafting_views":
                return ListDraftingViews(parts);
            case "nx_list_dimensions":
                return ListDimensions(parts);
            case "nx_list_annotations":
                return ListAnnotations(parts);
            case "nx_create_note":
                return CreateNote(parts);
            case "nx_create_diameter_dimension":
                return CreateDiameterDimension(parts);
            case "nx_create_cylindrical_dimension":
                return CreateCylindricalDim(parts);
            case "nx_list_view_curves":
                return ListViewCurves(parts);
            case "nx_create_radius_dimension":
                return CreateRadiusDimension(parts);
            case "nx_delete_annotation":
                return DeleteAnnotation(parts);
            case "nx_set_dimension_value":
                return SetDimensionValue(parts);
            case "nx_set_dimension_fit":
                return SetDimensionFit(parts);
            case "nx_export_pdf":
                return ExportPdf(parts);
            case "nx_export_image":
                return ExportImage(parts);
            case "nx_measure_distance":
                return MeasureDistance(parts);
            case "nx_measure_angle":
                return MeasureAngle(parts);
            case "nx_mass_properties":
                return MassProperties(parts);
            case "nx_create_centerline":
                return CreateCenterline(parts);
            case "nx_create_roughness":
                return CreateRoughness(parts);
            case "nx_create_detail_view":
                return CreateDetailView(parts);
            case "nx_create_title_block":
                return CreateTitleBlock(parts);
            case "nx_set_attribute":
                return SetAttributeCmd(parts);
            case "nx_set_component_attribute":
                return SetComponentAttribute(parts);
            case "nx_move_component":
                return MoveComponentCmd(parts);
            case "nx_draw_line":
                return DrawLine(parts);
            case "nx_draw_arc":
                return DrawArc(parts);
            case "nx_delete_drawing_object":
                return DeleteDrawingObject(parts);
            case "nx_read_annotations":
                return ReadAnnotations(parts);
            case "nx_read_view_borders":
                return ReadViewBorders(parts);
            case "nx_move_view":
                return MoveDrawingView(parts);
            case "nx_move_annotation":
                return MoveAnnotation(parts);
            case "nx_list_attributes":
                return ListAttributes(parts);
            case "nx_create_sheet_border":
                return CreateSheetBorder(parts);
            case "nx_export_dwg":
                return ExportDwg(parts);
            // ---- drafting: view update + dimension annotation ------------
            case "nx_update_views":
                return UpdateViewsCmd();
            case "nx_create_dimension":
                return CreateDimension(parts);
            case "nx_create_angle_dimension":
                return CreateAngleDimension(parts);
            case "nx_export_step":
                return ExportStep(parts);
            case "nx_export_iges":
                return ExportIges(parts);
            case "nx_open_part":
                return OpenPart(parts);
            case "nx_close_part":
                return ClosePart(parts);
            case "nx_list_sketches":
                return ListObjects("Sketches", "sketch");
            case "nx_list_bodies":
                return ListObjects("Bodies", "body");
            case "nx_list_features":
                return ListObjects("Features", "feature");
            case "nx_list_edges":
                return ListEdges(parts);
            case "nx_list_faces":
                return ListFaces(parts);
            case "nx_list_holes":
                return ListHoles(parts);
            case "nx_list_op_faces":
                return ListOpFaces(parts);
            case "nx_list_body_bboxes":
                return ListBodyBoxes(parts);
            case "nx_list_threads":
                return ListThreads(parts);
            case "nx_list_assembly_stock":
                return ListAsmStock(parts);
            case "nx_probe_face":
                return ProbeFace(parts);
            case "nx_get_selection":
                return GetSelection();
            case "nx_face_provenance":
                return FaceProvenance(parts);
            case "nx_set_color":
                return SetColor(parts);
            case "nx_set_layer":
                return SetLayer(parts);
            case "nx_list_layers":
                return ListLayersCmd(parts);
            case "nx_set_layer_status":
                return SetLayerStatus(parts);
            case "nx_create_datum_plane":
                return CreateDatumPlane(parts);
            case "nx_create_datum_axis":
                return CreateDatumAxis(parts);
            case "nx_get_wcs":
                return GetWcs(parts);
            case "nx_set_wcs":
                return SetWcs(parts);
            case "nx_map_point":
                return MapPointCmd(parts);
            case "nx_probe_uisel":
                return ProbeUiSelection();
            case "nx_read_sketch":
                return ReadSketch(parts);
            case "nx_undo":
                return Undo();
            case "nx_build_plate_test":
                return BuildPlateTest();
            case "create_block":
                return CreateBlock(parts);
            case "nx_create_id_symbol":
                return CreateIdSymbol(parts);
            case "nx_create_datum_symbol":
                return CreateDatumSymbol(parts);
            case "nx_create_gdt_frame":
                return CreateGdtFrame(parts);
            case "nx_create_wave_link":
                return CreateWaveLink(parts);
            case "nx_create_section_view":
                return CreateSectionView(parts);
            case "nx_add_section_segment":
                return AddSectionSegment(parts);
            case "nx_create_auxiliary_view":
                return CreateAuxiliaryView(parts);
            case "nx_create_revolved_section":
                return CreateRevolvedSection(parts);
            case "nx_delete_view":
                return DeleteViewCmd(parts);
            case "nx_list_assembly":
                return ListAssembly(parts);
            case "nx_add_component":
                return AddComponentCmd(parts);
            case "nx_create_weld_symbol":
                return CreateWeldSymbol(parts);
            case "nx_create_symb_thread":
                return CreateSymbThreadCmd(parts);
            case "nx_probe_symb_thread":
                return ProbeSymbThread(parts);
            case "nx_probe_symb_ask":
                return ProbeSymbAsk(parts);
            case "nx_probe_symb_createm":
                return ProbeSymbCreateM(parts);
            case "nx_probe_sxline":
                return ProbeSxline(parts);
            case "nx_probe_viewcurves":
                return ProbeViewCurves(parts);
            case "nx_probe_viewmap":
                return ProbeViewMap(parts);
            case "nx_probe_leader":
                return ProbeLeader(parts);
            case "nx_draw_thread":
                return DrawThreadCmd(parts);
            case "nx_probe_holetable2":
            case "nx_create_hole_table":
                return CreateHoleTable2(parts);
            case "nx_probe_feat_exps":
            case "nx_list_feature_exps":
                return ProbeFeatExps(parts);
            case "nx_probe_exp_edit":
            case "nx_set_feature_exp":
                return ProbeExpEdit(parts);
            case "nx_probe_tabnot":
                return ProbeTabnot(parts);
            case "nx_probe_tabnot2":
            case "nx_probe_tabnot3":
            case "nx_probe_tabnot4":
            case "nx_probe_tabnot5":
                return ProbeTabnot5(parts);
            case "nx_probe_tabnot7":
                return ProbeTabnot7(parts);
                return ProbeTabnot4(parts);
                return ProbeTabnot3(parts);
                return ProbeTabnot2(parts);
            case "nx_create_stock":
                return CreateStock(parts);
            case "nx_create_table":
                return CreateTableCmd(parts);
            case "nx_set_feature_suppressed":
                return SetFeatureSuppressed(parts);
            case "nx_delete_feature":
                return DeleteFeatureCmd(parts);
            case "nx_probe_feat_children":
                return ProbeFeatChildren(parts);
            case "nx_check_interference":
                return CheckInterference(parts);
            case "nx_save_part_as":
                return SavePartAs(parts);
            case "nx_list_component_faces":
                return ListComponentFaces(parts);
            case "nx_list_component_edges":
                return ListComponentEdges(parts);
            case "nx_create_constraint":
                return CreateConstraint(parts);
            case "nx_list_constraints":
                return ListConstraints(parts);
            case "nx_delete_constraint":
                return DeleteConstraintCmd(parts);
            default:
                return ErrJson("unknown command: " + cmd);
        }
    }

    // ---- commands ------------------------------------------------------
    private static string Status()
    {
        if (_session == null) _session = Session.GetSession();
        try
        {
            // The NX work part is authoritative. _part may become an inactive
            // wrapper when the user closes/switches parts outside the Loader.
            NXOpen.Part work = _session.Parts.Work;
            if (work == null)
            {
                if (_part != null || _partPath != null) ResetTaskState();
                _part = null;
                _partPath = null;
                return "{\"ok\":true,\"ready\":true,\"loader\":\"nx_mcp_loader\",\"nx\":\"" + Esc(NxVersion()) + "\"," +
                       "\"part\":\"\",\"sketches\":0,\"bodies\":0}";
            }

            string fullPath = "";
            try { fullPath = work.FullPath; } catch { }
            _part = work;
            _partPath = fullPath;

            // Keep an unsaved active part visible to Runner preflight so it is
            // never mistaken for "no active part".
            string partName = string.IsNullOrEmpty(fullPath)
                ? "<unsaved-active-part>"
                : fullPath;

            return "{\"ok\":true,\"ready\":true,\"loader\":\"nx_mcp_loader\",\"nx\":\"" + Esc(NxVersion()) + "\"," +
                   "\"part\":\"" + Esc(partName) + "\",\"sketches\":" + _sketches.Count +
                   ",\"bodies\":" + _bodies.Count + "}";
        }
        catch (Exception e)
        {
            Log("status ERR: " + e.Message);
            return ErrJson("status failed: " + e.Message);
        }
    }

    /// <summary>
    /// [NX12 port] Report the ACTUAL running NX version instead of the hardcoded
    /// "2506" marketing string the upstream project compiled in. Upstream only ever
    /// validated on NX 2506, so clients would otherwise be told the wrong version.
    /// GetEnvironmentVariableValue exists since NX7.5.0, so it is safe on NX 12.
    /// </summary>
    private static string NxVersion()
    {
        try
        {
            if (_session != null)
            {
                string v = _session.GetEnvironmentVariableValue("UGII_VERSION");
                if (!string.IsNullOrEmpty(v)) return v.Trim();
            }
        }
        catch { }
        try
        {
            string v2 = Environment.GetEnvironmentVariable("UGII_VERSION");
            if (!string.IsNullOrEmpty(v2)) return v2.Trim();
        }
        catch { }
        return "unknown";
    }

    // ---- drafting (2D drawing) ---------------------------------------
    // Ported from CAD-Agent-Hub (MCP/UG/nx_remote_ops.py :: _op_create_drawing_sheet
    // / _op_create_projected_view). Those sequences were validated by that project;
    // the exact members were then confirmed against the NX 12 NXOpen.xml.
    // Every NXOpen call is guarded so a failure returns JSON instead of killing NX.

    private static DrawingSheet CurrentSheet()
    {
        if (_part == null) throw new Exception("no active part; run nx_create_part first");
        DrawingSheet s = _part.DrawingSheets.CurrentDrawingSheet;
        if (s == null) throw new Exception("no drawing sheet is currently open");
        return s;
    }

    private static DrawingSheet.StandardSheetSize ParseSheetSize(string token)
    {
        switch (token.Trim().ToUpperInvariant())
        {
            case "A0": return DrawingSheet.StandardSheetSize.A0;
            case "A1": return DrawingSheet.StandardSheetSize.A1;
            case "A2": return DrawingSheet.StandardSheetSize.A2;
            case "A3": return DrawingSheet.StandardSheetSize.A3;
            case "A4": return DrawingSheet.StandardSheetSize.A4;
            default: throw new Exception("size must be A0/A1/A2/A3/A4, got '" + token + "'");
        }
    }

    // nx_create_drawing_sheet <name> [size] [first|third] [scale] [model_view]
    private static string CreateDrawingSheet(string[] parts)
    {
        if (parts.Length < 2)
            return ErrJson("usage: nx_create_drawing_sheet <name> [A0..A4] [first|third] [scale] [model_view]");
        try
        {
            _session = Session.GetSession();
            if (_part == null) return ErrJson("no active part; run nx_create_part first");

            string name = parts[1];
            string sizeToken = parts.Length > 2 ? parts[2] : "A4";
            DrawingSheet.StandardSheetSize size = ParseSheetSize(sizeToken);

            string projToken = parts.Length > 3 ? parts[3].Trim().ToLowerInvariant() : "first";
            DrawingSheet.ProjectionAngleType proj =
                (projToken == "third") ? DrawingSheet.ProjectionAngleType.ThirdAngle
                                       : DrawingSheet.ProjectionAngleType.FirstAngle;
            if (projToken != "first" && projToken != "third")
                return ErrJson("projection must be 'first' or 'third'");

            double numerator = parts.Length > 4 ? D(parts[4]) : 1.0;
            if (numerator <= 0) return ErrJson("scale must be > 0");
            double denominator = 1.0;

            // [NX12 port] DrawingSheetCollection.InsertSheet is deprecated exactly in
            // NX12.0.0; use the recommended DraftingDrawingSheetCollection instead.
            // The InsertSheet signatures are identical, so this is a drop-in swap.
            DrawingSheet sheet = _part.DraftingDrawingSheets.InsertSheet(name, size, numerator, denominator, proj);
            sheet.Open();

            // Place a base view at roughly the left-of-centre of the sheet, mirroring
            // what CAD-Agent-Hub does with an explicit A4 coordinate.
            string baseNote = "";
            try
            {
                string mvName = parts.Length > 5 ? parts[5].Trim() : "Top";
                ModelingView mv;
                try { mv = _part.ModelingViews.FindObject(mvName); }
                catch { mv = _part.ModelingViews.WorkView; }

                double sx, sy;
                try { sx = sheet.Length; sy = sheet.Height; }
                catch { sx = 297.0; sy = 210.0; }
                if (sx <= 0 || sy <= 0) { sx = 297.0; sy = 210.0; }

                DraftingView bv = sheet.SheetDraftingViews.CreateBaseView(
                    mv, new Point3d(sx * 0.42, sy * 0.5, 0.0), numerator / denominator, false);
                try { baseNote = " base=" + bv.JournalIdentifier; } catch { }
            }
            catch (Exception e2)
            {
                baseNote = " base_view_failed: " + e2.Message;
            }

            int count = 0;
            try { count = sheet.GetDraftingViews().Length; } catch { }

            try { ForceUpdateSheet(sheet); } catch { }

            return OkJson("sheet", sheet.Name, "created size=" + sizeToken.ToUpperInvariant()
                + " views=" + count + baseNote);
        }
        catch (Exception e)
        {
            return ErrJson("create_drawing_sheet failed: " + e.Message);
        }
    }

    // model-space anchor point for view builders: bbox centre of the first
    // solid body. The GUI journals anchor AlignmentPoint at a model point of
    // the parent view; the bbox centre is a sane part-agnostic choice for
    // orthographic views.
    private static Point ModelAnchorPoint(out Point3d centre)
    {
        centre = new Point3d(0.0, 0.0, 0.0);
        try
        {
            double[] bb = new double[6];
            NXOpen.UF.UFSession uf = NXOpen.UF.UFSession.GetUFSession();
            Body[] bodies = _part.Bodies.ToArray();
            foreach (Body b in bodies)
            {
                if (!b.IsSolidBody) continue;
                uf.Modl.AskBoundingBox(b.Tag, bb);
                centre = new Point3d((bb[0] + bb[3]) / 2.0,
                                     (bb[1] + bb[4]) / 2.0,
                                     (bb[2] + bb[5]) / 2.0);
                break;
            }
        }
        catch (Exception e) { Log("anchor bbox warn: " + e.Message); }
        return _part.Points.CreatePoint(centre);
    }

    // nx_create_projected_view <x> <y> [parent_view_id] [view_name]
    // 2026-11-11 journal port (受阻项 §4b): the SheetDraftingViews
    // .CreateProjectedView one-liner creates a view object whose content never
    // renders (§4b). The GUI never uses it - it goes through
    // DraftingViews.CreateProjectedViewBuilder with Parent / AlignmentPoint /
    // Placement / Style (work/journal_capture/projected_view.cs + aux_view.cs:
    // three committed samples, incl. the Hingeline.Inferred orthogonal one).
    // The one-liner stays as a fallback if the builder route throws.
    private static string CreateProjectedView(string[] parts)
    {
        if (parts.Length < 3)
            return ErrJson("usage: nx_create_projected_view <x> <y> [parent_view_id] [view_name]");
        try
        {
            _session = Session.GetSession();
            if (_part == null) return ErrJson("no active part; run nx_create_part first");
            try { _session.ApplicationSwitchImmediate("UG_APP_DRAFTING"); }
            catch (Exception ea) { Log("app switch warn: " + ea.Message); }

            DrawingSheet sheet = CurrentSheet();
            DraftingView[] views = sheet.GetDraftingViews();
            if (views == null || views.Length == 0) return ErrJson("sheet has no drafting views");

            string token = parts.Length > 3 ? parts[3].Trim() : "";
            DraftingView parent = views[0];
            if (!string.IsNullOrEmpty(token))
            {
                bool found = false;
                for (int i = 0; i < views.Length; i++)
                {
                    string nm = ""; try { nm = views[i].Name; } catch { }
                    string ji = ""; try { ji = views[i].JournalIdentifier; } catch { }
                    if (token == i.ToString() || token == nm || token == ji)
                    {
                        parent = views[i];
                        found = true;
                        break;
                    }
                }
                if (!found) return ErrJson("parent_view_id did not match a drafting view: " + token);
            }

            double x = D(parts[1]);
            double y = D(parts[2]);

            int before = 0;
            try { before = sheet.GetDraftingViews().Length; } catch { }

            DraftingView pv = null;
            string route = "";
            // builder route - the GUI-verified sequence (§4b journal port)
            try
            {
                NXOpen.Drawings.ProjectedViewBuilder pvb =
                    _part.DraftingViews.CreateProjectedViewBuilder(null);
                try
                {
                    pvb.Placement.Associative = true;
                    pvb.Placement.AlignmentMethod =
                        NXOpen.Drawings.ViewPlacementBuilder.Method.PerpendicularToHingeLine;
                    pvb.Placement.AlignmentOption =
                        NXOpen.Drawings.ViewPlacementBuilder.Option.ModelPoint;
                    pvb.Placement.Associative = false;
                    pvb.SecondaryComponents.ObjectType =
                        NXOpen.Drawings.DraftingComponentSelectionBuilder.Geometry.PrimaryGeometry;
                    // orthogonal projection: auto hinge line (J4 aux_view.cs
                    // builder3 sample - the committed Inferred orthogonal view)
                    pvb.Style.ViewStyleOrientation.HingeLine.VectorOption =
                        NXOpen.Drawings.HingeLineBuilder.Hingeline.Inferred;
                    pvb.Parent.View.Value = parent;
                    try { pvb.Style.ViewStyleBase.PartName = _part.FullPath; } catch { }
                    try { pvb.Style.ViewStyleGeneral.ExtractedEdges =
                        NXOpen.Preferences.GeneralExtractedEdgesOption.Associative; } catch { }
                    Point3d anchor;
                    Point anchorPt = ModelAnchorPoint(out anchor);
                    pvb.Placement.AlignmentPoint.SetValue(anchorPt, parent, anchor);
                    pvb.Placement.AlignmentView.Value = parent;
                    pvb.Placement.Placement.SetValue(null, _part.Views.WorkView,
                        new Point3d(x, y, 0.0));
                    pvb.Commit();
                    route = "builder";
                }
                finally { try { pvb.Destroy(); } catch { } }

                DraftingView[] after = sheet.GetDraftingViews();
                if (after.Length > before) pv = after[after.Length - 1];
            }
            catch (Exception eb)
            {
                Log("projected builder route failed (" + eb.Message + "); one-liner fallback");
            }

            // one-liner fallback (known not to render content, keeps tool alive)
            if (pv == null)
            {
                pv = sheet.SheetDraftingViews.CreateProjectedView(parent, new Point3d(x, y, 0.0));
                route = "one-liner";
            }

            if (parts.Length > 4 && !string.IsNullOrEmpty(parts[4].Trim()))
            {
                try { pv.SetName(parts[4].Trim()); } catch { }
            }
            // optional explosion=<name> attaches an assembly explosion state
            // to this view (UF_ASSEM_set_view_explosion) - 爆炸图入工艺卡；
            // 挂接失败只降级为警告，不拖垮视图创建
            string expNote = "";
            for (int i = 3; i < parts.Length; i++)
            {
                string t = parts[i].Trim();
                if (t.StartsWith("explosion=", StringComparison.OrdinalIgnoreCase))
                {
                    string ename = t.Substring(10).Trim();
                    try
                    {
                        NXOpen.Assemblies.Explosion e = FindExplosion(ename);
                        NXOpen.UF.UFSession.GetUFSession().Assem.SetViewExplosion(pv.Tag, e.Tag);
                        expNote = " explosion=" + ename;
                    }
                    catch (Exception ee)
                    {
                        expNote = " explosion_attach_failed: " + ee.Message;
                    }
                }
            }
            try { ForceUpdateSheet(sheet); } catch { }

            string id = ""; try { id = pv.JournalIdentifier; } catch { }
            int count = 0;
            try { count = sheet.GetDraftingViews().Length; } catch { }
            return OkJson("view", id, "projected view created via " + route
                + " views=" + count + expNote);
        }
        catch (Exception e)
        {
            return ErrJson("create_projected_view failed: " + e.Message);
        }
    }

    // nx_list_drawing_sheets
    private static string ListDrawingSheets(string[] parts)
    {
        try
        {
            if (_part == null) return ErrJson("no active part");
            var names = new List<string>();
            foreach (DrawingSheet s in _part.DrawingSheets.ToArray())
            {
                string ji = ""; try { ji = s.JournalIdentifier; } catch { }
                names.Add(s.Name + " (" + ji + ")");
            }
            return OkJsonList("sheets", names, "found " + names.Count + " sheet(s)");
        }
        catch (Exception e)
        {
            return ErrJson("list_drawing_sheets failed: " + e.Message);
        }
    }

    // nx_list_drafting_views
    private static string ListDraftingViews(string[] parts)
    {
        try
        {
            DrawingSheet sheet = GetSheetToUse();
            var ids = new List<string>();
            foreach (DraftingView v in sheet.GetDraftingViews())
            {
                string nm = ""; try { nm = v.Name; } catch { }
                string ji = ""; try { ji = v.JournalIdentifier; } catch { }
                bool ood = false; try { ood = v.IsOutOfDate; } catch { }
                // format: journalIdentifier | name | out_of_date(0/1)
                ids.Add(ji + "|" + nm + "|" + (ood ? "1" : "0"));
            }
            return OkJsonList("views", ids, "found " + ids.Count + " view(s)");
        }
        catch (Exception e)
        {
            return ErrJson("list_drafting_views failed: " + e.Message);
        }
    }

    // nx_update_views  — force every drafting view on the current sheet to a
    // fully-up-to-date state. Previously CreateProjectedView only called
    // RefreshCurrentSheet(), which leaves the views flagged out-of-date (the
    // "clock" icon in the Part Navigator). A real update is what clears it.
    private static string UpdateViewsCmd()
    {
        try
        {
            _session = Session.GetSession();
            if (_part == null) return ErrJson("no active part");
            DrawingSheet sheet = GetSheetToUse();
            ForceUpdateSheet(sheet);
            int n = 0;
            try { n = sheet.GetDraftingViews().Length; } catch { }
            return OkJson("updated", n.ToString(), "updated " + n + " view(s) on sheet " + sheet.Name);
        }
        catch (Exception e)
        {
            return ErrJson("update_views failed: " + e.Message);
        }
    }

    // Performs a genuine view update (not just a sheet refresh) and then
    // refreshes the sheet. Used after every drafting operation so the Part
    // Navigator never shows an out-of-date / clock status.
    private static void ForceUpdateSheet(DrawingSheet sheet)
    {
        Session.UndoMarkId mark = _session.SetUndoMark(Session.MarkVisibility.Invisible, "MCP Force Update Views");
        foreach (DraftingView v in sheet.GetDraftingViews())
        {
            try { v.Update(); }
            catch (Exception e) { Log("view update warn: " + e.Message); }
        }
        try { _session.UpdateManager.DoUpdate(mark); } catch { }
        try { _part.DrawingSheets.RefreshCurrentSheet(); } catch { }
    }

    private static DraftingView ResolveView(DrawingSheet sheet, string token)
    {
        DraftingView[] views = sheet.GetDraftingViews();
        if (views == null || views.Length == 0) throw new Exception("sheet has no drafting views");
        if (string.IsNullOrEmpty(token)) return views[0];
        foreach (DraftingView v in views)
        {
            string nm = ""; try { nm = v.Name; } catch { }
            string ji = ""; try { ji = v.JournalIdentifier; } catch { }
            string tg = ""; try { tg = v.Tag.ToString(); } catch { }
            if (token == nm || token == ji || token == tg) return v;
        }
        Log("ResolveView: '" + token + "' did not match; using first view " + views[0].Name);
        return views[0];
    }

    // Returns a pick point that lies on the geometry (midpoint of an edge, the
    // coordinate of a point). Used as the dimension associativity PickPoint so
    // the dimension stays associative to real model geometry.
    private static Point3d MidpointOfObject(NXOpen.TaggedObject obj)
    {
        try
        {
            NXOpen.Edge e = obj as NXOpen.Edge;
            if (e != null)
            {
                Point3d s, en;
                e.GetVertices(out s, out en);
                return new Point3d((s.X + en.X) / 2.0, (s.Y + en.Y) / 2.0, (s.Z + en.Z) / 2.0);
            }
            NXOpen.Point pt = obj as NXOpen.Point;
            if (pt != null)
            {
                Point3d c;
                try { c = pt.Coordinates; return c; } catch { }
            }
        }
        catch (Exception e) { Log("MidpointOfObject warn: " + e.Message); }
        return new Point3d(0.0, 0.0, 0.0);
    }

    // nx_create_dimension <view_id> <body_id> <first_edge_index> <second_edge_index>
    //   <pos_x> <pos_y> [measurement=horizontal|vertical|parallel] [upper=0.1] [lower=-0.1] [dim_name]
    // Creates an associative linear dimension between two model edges (selected
    // by their 0-based index from nx_list_edges, on the given body) inside the
    // specified drafting view, then applies a bilateral (two-line) tolerance.
    // Default tolerance is ±0.1 mm, matching the user's "标注尺寸公差±0.1".
    // Returns a usable drawing sheet: the current one if set, otherwise the
    // first sheet that has drafting views (and opens it so it becomes current).
    private static DrawingSheet GetSheetToUse()
    {
        DrawingSheet s = null;
        try { s = _part.DrawingSheets.CurrentDrawingSheet; } catch { }
        if (s != null) return s;
        foreach (DrawingSheet sh in _part.DrawingSheets)
        {
            try { if (sh.GetDraftingViews().Length > 0) { sh.Open(); return sh; } } catch { }
        }
        throw new Exception("no drawing sheet available");
    }

    // Resolves a drafting view by token across ALL sheets (not just the current
    // one) and returns its owning sheet, so dimensioning works even when no
    // sheet is flagged "current" in the session.
    private static DraftingView ResolveViewAnySheet(string token, out DrawingSheet sheet)
    {
        sheet = null;
        try
        {
            DrawingSheet cur = _part.DrawingSheets.CurrentDrawingSheet;
            if (cur != null)
            {
                DraftingView v = TryResolveInSheet(cur, token);
                if (v != null) { sheet = cur; return v; }
            }
        }
        catch { }
        foreach (DrawingSheet sh in _part.DrawingSheets)
        {
            DraftingView v = TryResolveInSheet(sh, token);
            if (v != null) { sheet = sh; return v; }
        }
        foreach (DrawingSheet sh in _part.DrawingSheets)
        {
            DraftingView[] vs = sh.GetDraftingViews();
            if (vs != null && vs.Length > 0) { sheet = sh; return vs[0]; }
        }
        throw new Exception("no drafting view found (token=" + token + ")");
    }

    private static DraftingView TryResolveInSheet(DrawingSheet sheet, string token)
    {
        DraftingView[] views = sheet.GetDraftingViews();
        if (views == null || views.Length == 0) return null;
        if (string.IsNullOrEmpty(token)) return views[0];
        foreach (DraftingView v in views)
        {
            string nm = ""; try { nm = v.Name; } catch { }
            string ji = ""; try { ji = v.JournalIdentifier; } catch { }
            string tg = ""; try { tg = v.Tag.ToString(); } catch { }
            if (token == nm || token == ji || token == tg) return v;
        }
        return null;
    }

    // strict view resolver for the new drafting commands: name/JournalIdentifier/
    // numeric index only - no silent "first view" fallback (an AI passing a wrong
    // view id must get an explicit error, not a section of the wrong view)
    private static DraftingView ResolveViewStrict(string token, out DrawingSheet sheet)
    {
        sheet = null;
        try
        {
            DrawingSheet cur = _part.DrawingSheets.CurrentDrawingSheet;
            if (cur != null)
            {
                DraftingView v = TryResolveIndexed(cur, token);
                if (v != null) { sheet = cur; return v; }
            }
        }
        catch { }
        foreach (DrawingSheet sh in _part.DrawingSheets)
        {
            DraftingView v = TryResolveIndexed(sh, token);
            if (v != null) { sheet = sh; return v; }
        }
        throw new Exception("view id '" + token + "' did not match a drafting view"
            + " (use a name/journal id/index from nx_list_drafting_views)");
    }

    private static DraftingView TryResolveIndexed(DrawingSheet sheet, string token)
    {
        DraftingView[] views = sheet.GetDraftingViews();
        if (views == null || views.Length == 0) return null;
        if (string.IsNullOrEmpty(token)) return null;
        int idx;
        if (int.TryParse(token, out idx) && idx >= 0 && idx < views.Length)
            return views[idx];
        foreach (DraftingView v in views)
        {
            string nm = ""; try { nm = v.Name; } catch { }
            string ji = ""; try { ji = v.JournalIdentifier; } catch { }
            if (token == nm || token == ji) return v;
        }
        return null;
    }

    // Builds the two-edge DimensionData shared by the linear and angular
    // dimension commands: model edges + ObjectView (the Associativity pattern
    // validated by nx_create_dimension).
    // For ANGULAR dimensions the recipe that actually computes an angle is
    // LineOption=ExistingLine with the pick points at the SHARED ENDPOINT of
    // the two edges (2026-11-06 matrix: Angle+midpoint and Angle+vertex both
    // compute 0/360 deg, None+vertex fails with NX "internal error",
    // ExistingLine+vertex measured 129.806 deg on a 50.19/129.81 edge pair;
    // ComputedSize is DEGREES for angular dims despite the name).
    private static NXOpen.Annotations.DimensionData NewTwoEdgeDimensionData(
        DraftingView view, Edge e1, Edge e2, bool angular)
    {
        NXOpen.Annotations.DimensionData ddd = _part.Annotations.NewDimensionData();
        NXOpen.Annotations.Associativity a1 = _part.Annotations.NewAssociativity();
        NXOpen.Annotations.Associativity a2 = _part.Annotations.NewAssociativity();

        NXOpen.Annotations.AssociativityLineOption lo = angular
            ? NXOpen.Annotations.AssociativityLineOption.ExistingLine
            : NXOpen.Annotations.AssociativityLineOption.None;

        Point3d p1 = MidpointOfObject(e1);
        Point3d p2 = MidpointOfObject(e2);
        if (angular)
        {
            // Shared endpoint of the two edges (nearest start/end pair).
            Point3d s1 = new Point3d(), e1e = new Point3d(), s2 = new Point3d(), e2e = new Point3d();
            try { e1.GetVertices(out s1, out e1e); e2.GetVertices(out s2, out e2e); } catch { }
            Point3d[] ends1 = { s1, e1e };
            Point3d[] ends2 = { s2, e2e };
            Point3d best = p1; double bd = double.MaxValue;
            foreach (Point3d q1 in ends1) foreach (Point3d q2 in ends2)
            {
                double dd = (q1.X - q2.X) * (q1.X - q2.X) + (q1.Y - q2.Y) * (q1.Y - q2.Y) + (q1.Z - q2.Z) * (q1.Z - q2.Z);
                if (dd < bd) { bd = dd; best = q1; }
            }
            p1 = best; p2 = best;
        }

        a1.FirstObject = e1;
        a1.SecondObject = null;
        a1.ObjectView = view;
        a1.PickPoint = p1;
        a1.PointOption = NXOpen.Annotations.AssociativityPointOption.OnCurve;
        a1.LineOption = lo;

        a2.FirstObject = e2;
        a2.SecondObject = null;
        a2.ObjectView = view;
        a2.PickPoint = p2;
        a2.PointOption = NXOpen.Annotations.AssociativityPointOption.OnCurve;
        a2.LineOption = lo;

        ddd.SetAssociativity(1, new NXOpen.Annotations.Associativity[] { a1 });
        ddd.SetAssociativity(2, new NXOpen.Annotations.Associativity[] { a2 });
        return ddd;
    }

    // fit= tolerance option (2026-11-14 shift 27): limits-and-fits codes on
    // linear / diameter dimensions - the shaft-bore fit annotation process
    // drawings need (GB/T 1800, e.g. Ø30H7, Ø30g6, Ø30H7/g6).
    //   fit=H7      uppercase deviation letter -> hole-basis (Ø30H7)
    //   fit=g6      lowercase letter -> shaft-basis (Ø30g6)
    //   fit=H7/g6   both sides -> fit-pair display (Ø30H7/g6)
    // fitshow= symbols|symbols_tol|symbols_limits|tol_only maps onto
    // NXOpen.Annotations.FitDisplayStyle (default: symbols, GB minimum).
    // API surface reflected offline 2026-11-14 from NXOpen.dll (NX 12):
    // ToleranceType.LimitsAndFits; Dimension.LimitFitDeviation/LimitFitGrade
    // (hole side), LimitFitShaftDeviation/LimitFitShaftGrade (shaft side of a
    // pair), LimitFitAnsiHoleType Hole/Shaft/Fit, LimitFitDisplayStyle; NX
    // computes the numeric deviations from its ISO tables and they read back
    // through UpperMetricToleranceValue/LowerMetricToleranceValue (hole) and
    // ShaftUpperToleranceValue/ShaftLowerToleranceValue (shaft).
    private class FitToleranceOpts
    {
        public string Code = "";   // e.g. "H7" / "g6" / "H7/g6"
        public string Show = "";   // FitDisplayStyle token, "" = symbols
        public bool AnySet { get { return Code.Length > 0; } }
    }

    // Splits "H7/g6" into hole/shaft sides and validates letter+grade shape.
    // Returns null on success, an error message otherwise. Grade accepts the
    // IT range 0..18 written with 1-2 digits ("01" is not a valid IT grade
    // code here - the dev letters of IT01 never pair with fits in GB drawings).
    private static string ParseFitCode(string code, out string holeDev, out int holeGrade,
                                       out string shaftDev, out int shaftGrade)
    {
        holeDev = ""; shaftDev = ""; holeGrade = -1; shaftGrade = -1;
        if (string.IsNullOrEmpty(code)) return "empty fit code";
        string[] sides = code.Split('/');
        if (sides.Length > 2) return "more than two sides in fit code: " + code;
        for (int i = 0; i < sides.Length; i++)
        {
            string s = sides[i].Trim();
            if (s.Length < 2 || s.Length > 3) return "bad fit side '" + s + "' (letter+grade, e.g. H7)";
            string letter = s.Substring(0, 1);
            string grade = s.Substring(1);
            int g;
            if (letter[0] < 'A' || letter[0] > 'z') return "bad fit letter '" + letter + "'";
            if (!int.TryParse(grade, NumberStyles.Integer, CultureInfo.InvariantCulture, out g)
                || g < 0 || g > 18) return "bad fit grade '" + grade + "' (0..18)";
            // Letter stored AS TYPED (GB convention: hole uppercase, shaft
            // lowercase). Live probes 2026-11-14:
            //   - hole-basis uppercase ("H7"/"K7", AnsiHoleType=Hole): NX
            //     computes exact table deviations (+0.021/0, +0.006/-0.015).
            //   - shaft-basis letters: the NX12 API never computes numeric
            //     deviations for AnsiHoleType=Shaft (any letter falls back to
            //     the g6 default in Upper/LowerMetricToleranceValue) and an
            //     UPPERCASED shaft letter even falls back to "g6" in the
            //     DISPLAY - so lowercase storage keeps at least the symbol
            //     correct; numerics are suppressed (calc=none) for shaft/pair.
            if (i == 0) { holeDev = letter; holeGrade = g; }
            else { shaftDev = letter; shaftGrade = g; }
        }
        if (sides.Length == 2 && char.IsLower(holeDev[0]))
            return "pair form hole first: fit=H7/g6 (uppercase hole side, lowercase shaft side)";
        return null;
    }

    // Applies the limits-and-fits tolerance to a dimension. Returns a
    // diagnostics string; a message starting with "fit parse:" is a caller-
    // visible rejection (bad code), anything else is best-effort warnings.
    private static string ApplyFitTolerance(NXOpen.Annotations.Dimension dim, FitToleranceOpts o)
    {
        string hd, sd; int hg, sg;
        string err = ParseFitCode(o.Code, out hd, out hg, out sd, out sg);
        if (err != null) return "fit parse: " + err;

        var sb = new System.Text.StringBuilder();
        NXOpen.Annotations.FitAnsiHoleType basis = (sd.Length == 0)
            ? (char.IsUpper(hd[0]) ? NXOpen.Annotations.FitAnsiHoleType.Hole
                                   : NXOpen.Annotations.FitAnsiHoleType.Shaft)
            : NXOpen.Annotations.FitAnsiHoleType.Fit;
        NXOpen.Annotations.FitDisplayStyle ds = NXOpen.Annotations.FitDisplayStyle.FitSymbols;
        {
            string show = (o.Show ?? "").ToLowerInvariant();
            if (show == "symbols_tol") ds = NXOpen.Annotations.FitDisplayStyle.FitSymbolsAndTolerances;
            else if (show == "symbols_limits") ds = NXOpen.Annotations.FitDisplayStyle.FitSymbolsAndLimits;
            else if (show == "tol_only") ds = NXOpen.Annotations.FitDisplayStyle.TolerancesOnly;
            else if (show.Length > 0 && show != "symbols") sb.Append("fitshow unknown:" + o.Show + ";");
        }

        // The DISPLAY pipeline reads the LinearTolerance-side fit fields (live
        // probe 2026-11-14: dimension-level-only "k6" still rendered the lt
        // default g6), so both levels must carry the code. LinearTolerance has
        // no shaft-side fields - the pair shaft stays dimension-level.
        try
        {
            NXOpen.Annotations.ILinearTolerance ltObj = (NXOpen.Annotations.ILinearTolerance)dim;
            NXOpen.Annotations.LinearTolerance lt = ltObj.GetTolerance();
            lt.ToleranceType = NXOpen.Annotations.ToleranceType.LimitsAndFits;
            try { lt.LimitFitAnsiHoleType = basis; } catch (Exception e) { sb.Append("ltHoleTypeErr:" + e.Message + ";"); }
            try { lt.LimitFitDeviation = hd; lt.LimitFitGrade = hg; } catch (Exception e) { sb.Append("ltFitErr:" + e.Message + ";"); }
            try { lt.LimitFitDisplayStyle = ds; } catch (Exception e) { sb.Append("ltShowErr:" + e.Message + ";"); }
            ltObj.SetTolerance(lt);
        }
        catch (Exception et) { sb.Append("typeErr:" + et.Message + ";"); }

        // Dimension-level mirror (basis: uppercase hole / lowercase shaft /
        // pair).
        try { dim.LimitFitAnsiHoleType = basis; } catch (Exception e) { sb.Append("holeTypeErr:" + e.Message + ";"); }
        try { dim.LimitFitDeviation = hd; } catch (Exception e) { sb.Append("devErr:" + e.Message + ";"); }
        try { dim.LimitFitGrade = hg; } catch (Exception e) { sb.Append("gradeErr:" + e.Message + ";"); }
        if (sd.Length > 0)
        {
            try { dim.LimitFitShaftDeviation = sd; } catch (Exception e) { sb.Append("shaftDevErr:" + e.Message + ";"); }
            try { dim.LimitFitShaftGrade = sg; } catch (Exception e) { sb.Append("shaftGradeErr:" + e.Message + ";"); }
        }
        else if (basis == NXOpen.Annotations.FitAnsiHoleType.Shaft)
        {
            // Probe 2026-11-14: the pair display renders LimitFitShaftDeviation
            // verbatim - maybe the single shaft-basis display reads the shaft
            // fields too. Mirror the code there; harmless if unused.
            try { dim.LimitFitShaftDeviation = hd; } catch { }
            try { dim.LimitFitShaftGrade = hg; } catch { }
        }
        try { dim.LimitFitDisplayStyle = ds; } catch (Exception e) { sb.Append("showErr:" + e.Message + ";"); }
        return sb.ToString();
    }

    // Read-back echo of a limits-and-fits dimension for the AI write/verify
    // loop: "fit=H7" / "fit=H7/g6". Empty string when the dimension is not
    // in LimitsAndFits mode. The shaft side is echoed only for the pair
    // display (Live 2026-11-14: NX keeps default shaft fields g6 populated
    // even on a hole-basis H7 dimension - the PDF shows plain "Ø25 H7" -
    // so the echo must follow LimitFitAnsiHoleType, not the raw field).
    // Positional arg reader that treats fit=/fitshow= option tokens as
    // absent, so the minimal pipe form (positional tail replaced by options,
    // e.g. "... 60 60 parallel fit=H7") parses - otherwise D("fit=H7")
    // throws a format exception (live probe 2026-11-14).
    private static string PlainArg(string[] parts, int i)
    {
        if (parts.Length <= i) return "";
        string t = parts[i];
        if (t.StartsWith("fit=", StringComparison.OrdinalIgnoreCase) ||
            t.StartsWith("fitshow=", StringComparison.OrdinalIgnoreCase)) return "";
        return t;
    }

    // Validates the fit= option BEFORE any dimension is created - a bad code
    // must not leave an orphan bilateral dimension behind (live 2026-11-14:
    // parse-after-create leaked one plain dim per rejected call).
    private static string ValidateFitOpts(FitToleranceOpts fit)
    {
        if (!fit.AnySet) return null;
        string hd, sd; int hg, sg;
        return ParseFitCode(fit.Code, out hd, out hg, out sd, out sg);
    }

    // Signed value for the fit calc echo: "+0.021" / "-0.007" (no "+-").    // Signed value for the fit calc echo: "+0.021" / "-0.007" (no "+-").
    private static string FSigned(double v)
    {
        return (v > 0 ? "+" : "") + F(v);
    }

    // Builds the " calc=..." segment for the fit response echo.
    // Hole/shaft-basis single codes surface through Upper/LowerMetricToleranceValue
    // (live 2026-11-14: Ø25 H7 -> +0.021/0, Ø25 g6 -> -0.007/-0.02, computed by
    // NX from its ISO tables). A PAIR (H7/g6) keeps those at the bilateral
    // leftovers - there the hole side is read off the LinearTolerance Value
    // objects instead, and if those still carry the bilateral leftovers the
    // segment is dropped (symbols-only display, GB minimum) so the response
    // never quotes numbers NX is not actually exposing.
    private static string FitCalcEcho(NXOpen.Annotations.Dimension dim,
                                      string code, double upper, double lower)
    {
        // Capability boundary (live probes 2026-11-14, see ParseFitCode):
        // NX12 computes exact table deviations ONLY for hole-basis codes
        // (AnsiHoleType=Hole). Shaft-basis and pair modes keep the g6 default
        // in Upper/LowerMetricToleranceValue no matter what letter is stored,
        // so the numeric echo would be a default masquerading as a lookup -
        // report calc=none instead (the drawing annotation itself is correct;
        // symbol display is verified in the live PDF assertions).
        try
        {
            if (dim.LimitFitAnsiHoleType != NXOpen.Annotations.FitAnsiHoleType.Hole)
                return " calc=none";
        }
        catch { return " calc=none"; }
        double hu = 0, hl = 0;
        try { hu = dim.UpperMetricToleranceValue; hl = dim.LowerMetricToleranceValue; } catch { }
        return " calc=" + FSigned(hu) + "/" + FSigned(hl);
    }

    private static string FitEcho(NXOpen.Annotations.Dimension dim)
    {
        try
        {
            if (dim.ToleranceType != NXOpen.Annotations.ToleranceType.LimitsAndFits) return "";
            // Letters echo as stored (= as typed; GB hole uppercase / shaft
            // lowercase).
            string hd = ""; int hg = 0;
            try { hd = dim.LimitFitDeviation; hg = dim.LimitFitGrade; } catch { }
            string txt = "fit=" + hd + hg;
            try
            {
                if (dim.LimitFitAnsiHoleType == NXOpen.Annotations.FitAnsiHoleType.Fit)
                {
                    string sd = dim.LimitFitShaftDeviation;
                    if (!string.IsNullOrEmpty(sd)) txt += "/" + sd + dim.LimitFitShaftGrade;
                }
            }
            catch { }
            return txt;
        }
        catch { return ""; }
    }

    private static string CreateDimension(string[] parts)
    {
        if (parts.Length < 7)
            return ErrJson("usage: nx_create_dimension <view_id> <body_id> <first_edge_index> <second_edge_index> <pos_x> <pos_y> [horizontal|vertical|parallel] [upper=0.1] [lower=-0.1] [dim_name]");
        try
        {
            _session = Session.GetSession();
            if (_part == null) return ErrJson("no active part; run nx_create_part first");

            DrawingSheet sheet;
            DraftingView view = ResolveViewAnySheet(parts[1].Trim(), out sheet);
            try { sheet.Open(); } catch { }

            Body body = ResolveBody(parts[2].Trim());
            Edge[] edges = body.GetEdges();
            int ei1 = int.Parse(parts[3], CultureInfo.InvariantCulture);
            int ei2 = int.Parse(parts[4], CultureInfo.InvariantCulture);
            if (ei1 < 0 || ei1 >= edges.Length) return ErrJson("first_edge_index out of range: " + ei1 + " (have " + edges.Length + ")");
            if (ei2 < 0 || ei2 >= edges.Length) return ErrJson("second_edge_index out of range: " + ei2 + " (have " + edges.Length + ")");
            Edge e1 = edges[ei1];
            Edge e2 = edges[ei2];

            double posx = D(parts[5]);
            double posy = D(parts[6]);

            string measurement = (parts.Length > 7 && !string.IsNullOrEmpty(parts[7].Trim()))
                ? parts[7].Trim().ToLowerInvariant() : "horizontal";
            double upper = PlainArg(parts, 8).Length > 0 ? D(PlainArg(parts, 8)) : 0.1;
            double lower = PlainArg(parts, 9).Length > 0 ? D(PlainArg(parts, 9)) : -0.1;
            string dimName = PlainArg(parts, 10).Length > 0 ? PlainArg(parts, 10).Trim() : "MCP_DIMENSION";

            // Option tokens after the positionals: fit=<code> [fitshow=...]
            FitToleranceOpts fit = new FitToleranceOpts();
            for (int i = 1; i < parts.Length; i++)
            {
                string t = parts[i];
                if (t.StartsWith("fit=", StringComparison.OrdinalIgnoreCase)) fit.Code = t.Substring(4).Trim();
                else if (t.StartsWith("fitshow=", StringComparison.OrdinalIgnoreCase)) fit.Show = t.Substring(8).Trim();
            }
            string fitErr = ValidateFitOpts(fit);
            if (fitErr != null) return ErrJson("fit parse: " + fitErr);

            NXOpen.Annotations.DimensionData ddd = NewTwoEdgeDimensionData(view, e1, e2, false);

            Point3d origin = new Point3d(posx, posy, 0.0);
            NXOpen.Annotations.Dimension dim;
            switch (measurement)
            {
                case "vertical":
                    dim = _part.Dimensions.CreateVerticalDimension(ddd, origin);
                    break;
                case "parallel":
                    dim = _part.Dimensions.CreateParallelDimension(ddd, origin);
                    break;
                default:
                    dim = _part.Dimensions.CreateHorizontalDimension(ddd, origin);
                    break;
            }
            try { dim.SetName(dimName); } catch { }

            // Force 2-decimal NOMINAL display so mid-tolerance values (99.96, 80.05)
            // are not rounded to 100 / 80 by NX's default 0-decimal precision.
            // NX 12 exposes these directly on Dimension (no DimensionStyle API yet).
            try
            {
                dim.NominalDecimalPlaces = 2;
                dim.MetricNominalDecimalPlaces = 2;
            }
            catch (Exception ep) { Log("precision warn: " + ep.Message); }

            // Apply bilateral (two-line) tolerance, or the limits-and-fits
            // code when fit= was given (fit supersedes the bilateral form).
            // Best-effort: if the dimension type does not support linear
            // tolerance we skip it.
            string fitTxt = "";
            if (fit.AnySet)
            {
                string diag = ApplyFitTolerance(dim, fit);
                if (diag.StartsWith("fit parse:")) return ErrJson(diag);
                if (diag.Length > 0) Log("fit warn: " + diag);
                fitTxt = FitEcho(dim);
            }
            else
            {
                try
                {
                    NXOpen.Annotations.ILinearTolerance ltObj = (NXOpen.Annotations.ILinearTolerance)dim;
                    NXOpen.Annotations.LinearTolerance lt = ltObj.GetTolerance();
                    lt.ToleranceType = NXOpen.Annotations.ToleranceType.BilateralTwoLines;
                    lt.SetUpperToleranceMm(new NXOpen.Annotations.Value(upper, null, 0));
                    lt.SetLowerToleranceMm(new NXOpen.Annotations.Value(lower, null, 0));
                    ltObj.SetTolerance(lt);
                }
                catch (Exception et) { Log("tolerance warn: " + et.Message); }

                // Tolerance decimals must be set AFTER the bilateral tolerance is
                // applied, otherwise the LinearTolerance assignment resets them to 0.
                try
                {
                    dim.ToleranceDecimalPlaces = 1;
                    dim.MetricToleranceDecimalPlaces = 1;
                }
                catch (Exception ep) { Log("tol precision warn: " + ep.Message); }
            }

            try { ForceUpdateSheet(sheet); } catch { }

            string jid = ""; try { jid = dim.JournalIdentifier; } catch { }
            double computed = 0.0; try { computed = dim.ComputedSize; } catch { }
            if (fitTxt.Length > 0)
            {
                // NX computes the numeric deviations from its ISO tables for
                // the fit code - echo them so the AI can verify the code took
                // (e.g. Ø30H7 -> calc=+0.021/0) without a separate read-back.
                string shaft = "";
                try
                {
                    // shaft deviations in pair mode hit the same NX12 table
                    // gap - symbols only (see FitCalcEcho comment)
                    
                }
                catch { }
                return OkJson("dimension", jid,
                    "created " + measurement + " dim name=" + dimName
                    + " value=" + F(computed) + " " + fitTxt
                    + FitCalcEcho(dim, fit.Code, upper, lower) + shaft);
            }
            return OkJson("dimension", jid,
                "created " + measurement + " dim name=" + dimName
                + " value=" + F(computed) + " tol=+" + F(upper) + "/" + F(lower));
        }
        catch (Exception e)
        {
            return ErrJson("create_dimension failed: " + e.Message);
        }
    }

    // nx_create_angle_dimension <view_id> <body_id> <e1> <e2> <pos_x> <pos_y> [arc=minor|major] [dim_name]
    // Angular dimension between two straight edges (斜面/锥面/倾角标注).
    // Same Associativity pattern as the linear dimension; the shortcut
    // factories CreateMajor/MinorAngularDimension(DimensionData, Point3d)
    // pick which arc between the lines gets measured (minor = the acute-ish
    // side, default; major = the reflex side). No linear tolerance here -
    // angular tolerances use d/m/s and are out of scope for now.
    private static string CreateAngleDimension(string[] parts)
    {
        if (parts.Length < 7)
            return ErrJson("usage: nx_create_angle_dimension <view_id> <body_id> <first_edge_index> <second_edge_index> <pos_x> <pos_y> [arc=minor|major] [dim_name]");
        try
        {
            _session = Session.GetSession();
            if (_part == null) return ErrJson("no active part; run nx_create_part first");

            DrawingSheet sheet;
            DraftingView view = ResolveViewAnySheet(parts[1].Trim(), out sheet);
            try { sheet.Open(); } catch { }

            Body body = ResolveBody(parts[2].Trim());
            Edge[] edges = body.GetEdges();
            int ei1 = int.Parse(parts[3], CultureInfo.InvariantCulture);
            int ei2 = int.Parse(parts[4], CultureInfo.InvariantCulture);
            if (ei1 < 0 || ei1 >= edges.Length) return ErrJson("first_edge_index out of range: " + ei1 + " (have " + edges.Length + ")");
            if (ei2 < 0 || ei2 >= edges.Length) return ErrJson("second_edge_index out of range: " + ei2 + " (have " + edges.Length + ")");
            Edge e1 = edges[ei1];
            Edge e2 = edges[ei2];

            double posx = D(parts[5]);
            double posy = D(parts[6]);

            string arc = "minor";
            string dimName = "MCP_ANGLE";
            for (int i = 7; i < parts.Length; i++)
            {
                string tok = parts[i];
                if (tok.StartsWith("arc=", StringComparison.OrdinalIgnoreCase))
                    arc = tok.Substring(4).Trim().ToLowerInvariant();
                else if (tok.StartsWith("name=", StringComparison.OrdinalIgnoreCase))
                    dimName = tok.Substring(5).Trim();
            }
            if (arc != "minor" && arc != "major")
                return ErrJson("arc must be minor or major, got '" + arc + "'");

            NXOpen.Annotations.DimensionData ddd = NewTwoEdgeDimensionData(view, e1, e2, true);
            Point3d origin = new Point3d(posx, posy, 0.0);

            NXOpen.Annotations.Dimension dim;
            if (arc == "major")
                dim = _part.Dimensions.CreateMajorAngularDimension(ddd, origin);
            else
                dim = _part.Dimensions.CreateMinorAngularDimension(ddd, origin);
            try { dim.SetName(dimName); } catch { }

            // 2-decimal nominal (degrees) so 45.5 does not round to 46.
            try
            {
                dim.NominalDecimalPlaces = 2;
                dim.MetricNominalDecimalPlaces = 2;
            }
            catch (Exception ep) { Log("angle precision warn: " + ep.Message); }

            try { ForceUpdateSheet(sheet); } catch { }

            string jid = ""; try { jid = dim.JournalIdentifier; } catch { }
            // ComputedSize for angular dimensions is already DEGREES
            // (verified 2026-11-06: 129.806 on a 129.81 deg edge pair).
            double deg = 0.0; try { deg = dim.ComputedSize; } catch { }
            return OkJson("angle_dimension", jid,
                "created " + arc + " angle dim name=" + dimName
                + " value=" + F(deg) + " deg");
        }
        catch (Exception e)
        {
            return ErrJson("create_angle_dimension failed: " + e.Message);
        }
    }

    // Resolves a body by its MCP id (from _bodies) or falls back to the first
    // solid body in the work part — matching the fallback used by nx_list_edges.
    private static Body ResolveBody(string id)
    {
        if (!string.IsNullOrEmpty(id))
        {
            Body b;
            if (_bodies.TryGetValue(id, out b)) return b;
        }
        Body[] all = _part.Bodies.ToArray();
        foreach (Body b in all) if (b.IsSolidBody) return b;
        if (all.Length > 0) return all[0];
        throw new Exception("no body in work part");
    }

    // nx_list_dimensions
    // Read-back of every dimension in the part: measured size + bilateral tolerance.
    // This closes the write/verify loop and lets an agent "read" an existing 2D
    // drawing (values and tolerances), not just create one.
    // Members confirmed present in NX 12: Part.Dimensions, Dimension.ComputedSize,
    // Dimension.UpperMetricToleranceValue / LowerMetricToleranceValue, ToleranceType.
    private static string ListDimensions(string[] parts)
    {
        try
        {
            if (_part == null) return ErrJson("no active part");
            var items = new List<string>();
            foreach (NXOpen.Annotations.Dimension dim in _part.Dimensions.ToArray())
            {
                string ji = "";  try { ji = dim.JournalIdentifier; } catch { }
                string nm = "";  try { nm = dim.Name; } catch { }
                double size = 0; try { size = dim.ComputedSize; } catch { }
                double up = 0, lo = 0;
                try { up = dim.UpperMetricToleranceValue; lo = dim.LowerMetricToleranceValue; } catch { }
                string tt = "";
                try { tt = dim.ToleranceType.ToString(); } catch { }
                string fitTxt = FitEcho(dim);
                // op= token (shift 31, 2026-11-15): the operation tag stamped
                // with nx_set_attribute OP <n> dim=<addr>;
                // nx_export_dimension_csv group_by=op groups the inspection
                // sheet by it. Read via GetUserAttributes (the typed
                // GetStringUserAttribute throws when the title is absent);
                // only the canonical "OP" title matches - no Chinese alias
                // here, the loader compiles on the ANSI code page (see
                // nx_create_gdt_frame). '|' in the value would shift the row
                // parse, so it is sanitized away.
                string opTxt = "";
                try
                {
                    // AttributeInformation is the nested type the NX12 .NET
                    // assembly returns from GetUserAttributes (same shape as
                    // the nx_list_attributes enumeration below).
                    foreach (NXOpen.NXObject.AttributeInformation a in dim.GetUserAttributes())
                    {
                        string at = "";
                        try { at = a.Title ?? ""; } catch { }
                        if (string.Equals(at, "OP", StringComparison.OrdinalIgnoreCase))
                        {
                            try { opTxt = a.StringValue ?? ""; } catch { }
                            break;
                        }
                    }
                }
                catch { }
                opTxt = (opTxt ?? "").Trim().Replace('|', ' ');
                items.Add(
                    ji + "|" + nm +
                    "|size=" + size.ToString("0.###", CultureInfo.InvariantCulture) +
                    "|tol=" + up.ToString("0.###", CultureInfo.InvariantCulture) +
                    "/" + lo.ToString("0.###", CultureInfo.InvariantCulture) +
                    "|" + tt +
                    (fitTxt.Length > 0 ? "|" + fitTxt : "") +
                    (opTxt.Length > 0 ? "|op=" + opTxt : ""));
            }
            return OkJsonList("dimensions", items, "found " + items.Count + " dimension(s)");
        }
        catch (Exception e)
        {
            return ErrJson("list_dimensions failed: " + e.Message);
        }
    }

    // ------------------------------------------------------------------
    // Optional leader-line support shared by the annotation commands
    // (note / roughness / datum symbol / GDT frame).
    //
    // Option tokens, placed right after the fixed positional args (and
    // before any free text): lv=<view_id> lb=<body_id> le=<edge_index>
    // [side=left|right]. The leader terminates with a filled arrow on the
    // midpoint of the given model edge as seen in the given drafting view -
    // the same model-edge + ObjectView resolution the dimensions use
    // (Associativity.FirstObject + ObjectView), so no view-curve conversion
    // is needed.
    //
    // Reflected 2026-11-06: DraftingNoteBuilder, FeatureControlFrameBuilder
    // (via DraftingFeatureControlFrameBuilder), DatumFeatureSymbolBuilder
    // (via DraftingDatumFeatureSymbolBuilder) and BaseSurfaceFinishBuilder
    // (via PmiAttributeBuilder -> DraftingSurfaceFinishBuilder) ALL expose
    // "LeaderBuilder Leader". LeaderData comes from
    // AnnotationManager.CreateLeaderData(); LeaderData.Leader is a
    // SelectDisplayableObject with the (obj, view, point) SetValue overload;
    // LeaderBuilder.Leaders is a LeaderDataList with Append().
    private class LeaderOpts
    {
        public string View = "";
        public string Body = "";
        public string Edge = "";
        public string Side = "";
        // lt=<tag> (2026-11-13 shift 24): pin the leader to a SHEET CURVE
        // by tag (nx_draw_line / nx_draw_thread rep output) instead of a
        // model edge - the thread designation label points at the drawn
        // thread-end line, which has no model edge of its own.
        public string Lt = "";
        // Sheet-coordinate midpoint of the lt= curve, echoed by callers
        // that surface leader_mid in their response.
        public double[] LeaderMid = null;
        // Optional lettering font name for the note text (font=<name>, e.g.
        // font=chinesef). NX fonts are integer IDs; resolved by name below.
        public string Font = "";
        public bool AnySet
        {
            get { return View.Length > 0 || Body.Length > 0 || Edge.Length > 0 || Side.Length > 0 || Lt.Length > 0; }
        }
        public bool Complete
        {
            get { return View.Length > 0 && Body.Length > 0 && Edge.Length > 0; }
        }
    }

    // Scans tokens from index i while they look like lv=/lb=/le=/lt=/side=/font=;
    // returns the index of the first token that is not an option.
    private static int ParseLeaderOpts(string[] parts, int i, LeaderOpts o)
    {
        while (i < parts.Length)
        {
            string t = parts[i];
            if (t.StartsWith("lv=", StringComparison.OrdinalIgnoreCase)) { o.View = t.Substring(3).Trim(); i++; }
            else if (t.StartsWith("lb=", StringComparison.OrdinalIgnoreCase)) { o.Body = t.Substring(3).Trim(); i++; }
            else if (t.StartsWith("le=", StringComparison.OrdinalIgnoreCase)) { o.Edge = t.Substring(3).Trim(); i++; }
            else if (t.StartsWith("lt=", StringComparison.OrdinalIgnoreCase)) { o.Lt = t.Substring(3).Trim(); i++; }
            else if (t.StartsWith("side=", StringComparison.OrdinalIgnoreCase)) { o.Side = t.Substring(5).Trim().ToLowerInvariant(); i++; }
            else if (t.StartsWith("font=", StringComparison.OrdinalIgnoreCase)) { o.Font = t.Substring(5).Trim(); i++; }
            else break;
        }
        return i;
    }

    // Sheet-coordinate anchor of a UF curve drawn on the sheet
    // (nx_draw_line / nx_draw_arc / nx_draw_thread rep output). Lines
    // anchor at the endpoint midpoint; arcs anchor at the MID-SPAN point
    // (half the swept angle start->end, wrap-corrected - a 3/4 thread arc
    // 90..360 deg anchors at 225 deg; a full circle 0..360 at 180 deg,
    // deterministic). AskArcData answers for UF-created sheet arcs even
    // though NX stores partial arcs as type-5 splines (nx_draw_arc
    // read-back already relies on this). Returns kind "line"/"arc", or
    // null when the tag is neither.
    private static double[] SheetCurveAnchor(Tag t, out string anchorKind)
    {
        anchorKind = "";
        try
        {
            NXOpen.UF.UFSession uf = NXOpen.UF.UFSession.GetUFSession();
            NXOpen.UF.UFCurve.Line rb = new NXOpen.UF.UFCurve.Line();
            uf.Curve.AskLineData(t, out rb);
            if (rb.start_point != null && rb.end_point != null
                && rb.start_point.Length >= 3 && rb.end_point.Length >= 3)
            {
                anchorKind = "line";
                return new double[] {
                    (rb.start_point[0] + rb.end_point[0]) / 2.0,
                    (rb.start_point[1] + rb.end_point[1]) / 2.0, 0.0 };
            }
        }
        catch { }
        try
        {
            NXOpen.UF.UFSession uf = NXOpen.UF.UFSession.GetUFSession();
            NXOpen.UF.UFCurve.Arc ab = new NXOpen.UF.UFCurve.Arc();
            uf.Curve.AskArcData(t, out ab);
            if (ab.arc_center != null && ab.arc_center.Length >= 2
                && ab.radius > 0.0)
            {
                double a0 = ab.start_angle, a1 = ab.end_angle;
                while (a1 < a0) a1 += 2.0 * Math.PI;   // CCW span
                double am = a0 + (a1 - a0) / 2.0;
                anchorKind = "arc";
                return new double[] {
                    ab.arc_center[0] + ab.radius * Math.Cos(am),
                    ab.arc_center[1] + ab.radius * Math.Sin(am), 0.0 };
            }
        }
        catch { }
        return null;
    }

    // Character-font lookup by name. NX lettering fonts are integer IDs
    // (indexes into the part font table); UFDrf.GetCharFont maps id -> name.
    // Returns the id, or 0 when not found ('avail' then lists all names in
    // the table so the caller can show usable font= values in the error).
    private static int FindCharacterFontByName(string want, out string avail)
    {
        avail = "";
        try
        {
            NXOpen.UF.UFSession uf = NXOpen.UF.UFSession.GetUFSession();
            var names = new List<string>();
            for (int i = 1; i <= 40; i++)
            {
                string nm = null;
                try { uf.Drf.GetCharFont(i, out nm); } catch { continue; }
                if (string.IsNullOrEmpty(nm)) continue;
                names.Add(i + "=" + nm);
                if (string.Equals(nm, want, StringComparison.OrdinalIgnoreCase)) return i;
            }
            avail = string.Join(",", names.ToArray());
        }
        catch (Exception ex) { avail = "font lookup failed: " + ex.Message; }
        return 0;
    }

    // Appends one straight leader to the builder's LeaderBuilder. Returns an
    // error message or null on success / when no leader was requested. Must
    // be called BEFORE Commit() so the annotation is created with the leader.
    private static string AttachLeader(LeaderOpts o, NXOpen.Annotations.LeaderBuilder lb)
    {
        if (!o.AnySet) return null;
        if (o.Lt.Length > 0)
        {
            // lt=<tag>: pin to a SHEET curve. Live-probed 2026-11-13
            // (nx_probe_leader, work/probe_leader_20261113.py): the variant
            // that lands the arrow ON the curve is SetValue(curve, null,
            // sheetPoint) - passing the parent view makes NX reinterpret
            // the point as MODEL coordinates and the arrow flies off.
            if (o.View.Length > 0 || o.Body.Length > 0 || o.Edge.Length > 0)
                return "lt= (sheet curve tag) is mutually exclusive with"
                    + " lv/lb/le (model edge leader)";
            int ltVal;
            if (!int.TryParse(o.Lt, NumberStyles.Integer, CultureInfo.InvariantCulture, out ltVal)
                || ltVal <= 0)
                return "lt= is not a tag number: '" + o.Lt + "'";
            NXOpen.TaggedObject raw;
            try { raw = NXOpen.Utilities.NXObjectManager.Get((Tag)ltVal); }
            catch (Exception gg)
            {
                return "lt= tag " + ltVal + " resolves to nothing (stale or"
                    + " invalid session tag: " + gg.Message + ")";
            }
            NXOpen.DisplayableObject disp = raw as NXOpen.DisplayableObject;
            if (disp == null)
                return "lt= tag " + ltVal + " is not a displayable object ("
                    + (raw != null ? raw.GetType().Name : "null")
                    + " - stale session tag?)";
            string akind;
            double[] mid = SheetCurveAnchor((Tag)ltVal, out akind);
            if (mid == null)
                return "lt= tag " + ltVal + " is not a sheet line or arc"
                    + " (anchor lookup failed - only curves drawn by"
                    + " nx_draw_line / nx_draw_arc / thread reps can take"
                    + " lt= leaders)";
            try
            {
                NXOpen.Annotations.LeaderData ld = _part.Annotations.CreateLeaderData();
                ld.Leader.SetValue(disp, null, new Point3d(mid[0], mid[1], mid[2]));
                ld.Arrowhead = NXOpen.Annotations.LeaderData.ArrowheadType.FilledArrow;
                ld.TerminatorType = NXOpen.Annotations.LeaderData.LeaderType.Plain;
                // side= also applies to the sheet-curve family (2026-11-14
                // shift 25; before this the Python layer dropped side= for
                // lt= via an early return, and the loader pinned Inferred)
                if (o.Side == "left") ld.StubSide = NXOpen.Annotations.LeaderSide.Left;
                else if (o.Side == "right") ld.StubSide = NXOpen.Annotations.LeaderSide.Right;
                else ld.StubSide = NXOpen.Annotations.LeaderSide.Inferred;
                lb.Leaders.Append(ld);
                o.LeaderMid = mid;
                return null;
            }
            catch (Exception ex) { return "attach sheet-curve leader failed: " + ex.Message; }
        }
        if (!o.Complete)
            return "leader needs lv=<view_id> lb=<body_id> le=<edge_index> together"
                + " (got lv='" + o.View + "' lb='" + o.Body + "' le='" + o.Edge + "')";
        try
        {
            DrawingSheet sheet;
            DraftingView view = ResolveViewAnySheet(o.View, out sheet);
            Body body = ResolveBody(o.Body);
            Edge[] edges = body.GetEdges();
            int ei;
            if (!int.TryParse(o.Edge, NumberStyles.Integer, CultureInfo.InvariantCulture, out ei))
                return "leader edge index is not a number: '" + o.Edge + "'";
            if (ei < 0 || ei >= edges.Length)
                return "leader edge_index out of range: " + ei + " (have " + edges.Length + ")";
            Edge e = edges[ei];

            NXOpen.Annotations.LeaderData ld = _part.Annotations.CreateLeaderData();
            ld.Leader.SetValue(e, view, MidpointOfObject(e));
            ld.Arrowhead = NXOpen.Annotations.LeaderData.ArrowheadType.FilledArrow;
            // TerminatorType is the NESTED enum LeaderData.LeaderType, not the
            // top-level NXOpen.Annotations.LeaderType (same trap as the FCF
            // ZoneShape nested enum).
            ld.TerminatorType = NXOpen.Annotations.LeaderData.LeaderType.Plain;
            if (o.Side == "left") ld.StubSide = NXOpen.Annotations.LeaderSide.Left;
            else if (o.Side == "right") ld.StubSide = NXOpen.Annotations.LeaderSide.Right;
            else ld.StubSide = NXOpen.Annotations.LeaderSide.Inferred;
            lb.Leaders.Append(ld);
            return null;
        }
        catch (Exception ex) { return "attach leader failed: " + ex.Message; }
    }

    // nx_create_note <pos_x> <pos_y> [lv=.. lb=.. le=.. [side=..]] <text...>
    // Technical-requirement / process text on the current drawing sheet.
    // Text is everything after the position and leader options (spaces
    // allowed); use '|' for line breaks.
    // Ported from CAD-Agent-Hub _op_create_drafting_note (validated sequence).
    private static string CreateNote(string[] parts)
    {
        if (parts.Length < 4)
            return ErrJson("usage: nx_create_note <pos_x> <pos_y> [lv=<view> lb=<body> le=<edge> [side=left|right]] <text...> (use | for line breaks)");
        try
        {
            _session = Session.GetSession();
            if (_part == null) return ErrJson("no active part; run nx_create_part first");

            double posx = D(parts[1]);
            double posy = D(parts[2]);

            // Optional leader options occupy tokens right after the position;
            // the free text starts at the first non-option token.
            LeaderOpts lo = new LeaderOpts();
            int ti = ParseLeaderOpts(parts, 3, lo);

            // Text == all remaining tokens re-joined, so it may contain spaces.
            var sb = new StringBuilder();
            for (int i = ti; i < parts.Length; i++)
            {
                if (i > ti) sb.Append(" ");
                sb.Append(parts[i]);
            }
            string raw = sb.ToString().Trim();
            if (raw.Length == 0) return ErrJson("note text is empty");

            string[] lines = raw.Split('|');
            for (int i = 0; i < lines.Length; i++) lines[i] = lines[i].Trim();

            string jid = "";
            string kind = "note";
            NXOpen.Annotations.DraftingNoteBuilder nb =
                // C# has no SimpleDraftingAid.Null (that is the Python spelling);
                // passing null creates a brand-new note, same as the other builders here.
                _part.Annotations.CreateDraftingNoteBuilder(null);
            try
            {
                // NOTE: keep the font resolution and the leader attach in the
                // SAME builder session; order between them does not matter
                // (live-probed 2026-11-14). The CJK-boxes mystery of shift 25
                // was NOT the order and NOT the arc target - it was the
                // Python _leader_tokens early-return on lt= that dropped
                // font=/side= (fixed loader_bridge.py 2026-11-14).
                string lerr = AttachLeader(lo, nb.Leader);
                if (lerr != null) return ErrJson(lerr);
                if (lo.Font.Length > 0)
                {
                    // CJK notes: the default lettering font has no Chinese
                    // glyphs (renders as boxes in PDF). Resolve the font by
                    // name; a fresh part's table may only hold Arial/blockfont/
                    // NX ANSI Symbols, so load the font on demand via
                    // BasePart.Fonts.AddFont (NX font name like chinesef or a
                    // Windows TTF name like SimSun - whatever NX can find).
                    string avail;
                    int fid = FindCharacterFontByName(lo.Font, out avail);
                    if (fid <= 0)
                    {
                        try { fid = _part.Fonts.AddFont(lo.Font); }
                        catch (Exception af) { avail = avail + "; AddFont failed: " + af.Message; }
                    }
                    if (fid <= 0)
                        return ErrJson("note font '" + lo.Font + "' not resolvable (table: " + avail + ")");
                    nb.Style.LetteringStyle.GeneralTextFont = fid;
                }
                nb.Text.TextBlock.SetText(lines);
                nb.Origin.OriginPoint = new Point3d(posx, posy, 0.0);
                nb.Origin.Anchor = NXOpen.Annotations.OriginBuilder.AlignmentPosition.TopLeft;
                // A note WITHOUT a leader commits as Note; WITH a leader NX
                // returns a Label (label = note + leader line). Cast to the
                // common base for naming/id; report the concrete kind.
                NXObject annObj = nb.Commit();
                NXOpen.Annotations.Note note = annObj as NXOpen.Annotations.Note;
                try { annObj.SetName("MCP_NOTE"); } catch { }
                try { jid = annObj.JournalIdentifier; } catch { }
                kind = (note != null) ? "note" : "label";
            }
            finally { try { nb.Destroy(); } catch { } }

            try { _part.DrawingSheets.RefreshCurrentSheet(); } catch { }
            return OkJson("note", jid, "created " + kind + " lines=" + lines.Length
                + (lo.AnySet ? " leader=yes" : ""));
        }
        catch (Exception e)
        {
            return ErrJson("create_note failed: " + e.Message);
        }
    }

    // nx_create_diameter_dimension <view_id> <body_id> <edge_index> <pos_x> <pos_y> [upper] [lower] [name]
    // Needed for shafts: a linear dimension between two edges cannot express a diameter.
    private static string CreateDiameterDimension(string[] parts)
    {
        if (parts.Length < 6)
            return ErrJson("usage: nx_create_diameter_dimension <view_id> <body_id> <edge_index> <pos_x> <pos_y> [upper=0.1] [lower=-0.1] [name]");
        try
        {
            _session = Session.GetSession();
            if (_part == null) return ErrJson("no active part; run nx_create_part first");

            DrawingSheet sheet;
            DraftingView view = ResolveViewAnySheet(parts[1].Trim(), out sheet);
            try { sheet.Open(); } catch { }

            Body body = ResolveBody(parts[2].Trim());
            Edge[] edges = body.GetEdges();
            int ei = int.Parse(parts[3], CultureInfo.InvariantCulture);
            if (ei < 0 || ei >= edges.Length)
                return ErrJson("edge_index out of range: " + ei + " (have " + edges.Length + ")");
            Edge e1 = edges[ei];

            double posx = D(parts[4]);
            double posy = D(parts[5]);
            double upper = PlainArg(parts, 6).Length > 0 ? D(PlainArg(parts, 6)) : 0.1;
            double lower = PlainArg(parts, 7).Length > 0 ? D(PlainArg(parts, 7)) : -0.1;
            string dimName = PlainArg(parts, 8).Length > 0 ? PlainArg(parts, 8).Trim() : "MCP_DIAMETER";

            // Option tokens after the positionals: fit=<code> [fitshow=...]
            FitToleranceOpts fit = new FitToleranceOpts();
            for (int i = 1; i < parts.Length; i++)
            {
                string t = parts[i];
                if (t.StartsWith("fit=", StringComparison.OrdinalIgnoreCase)) fit.Code = t.Substring(4).Trim();
                else if (t.StartsWith("fitshow=", StringComparison.OrdinalIgnoreCase)) fit.Show = t.Substring(8).Trim();
            }
            string fitErr = ValidateFitOpts(fit);
            if (fitErr != null) return ErrJson("fit parse: " + fitErr);

            NXOpen.Annotations.DimensionData ddd = _part.Annotations.NewDimensionData();
            NXOpen.Annotations.Associativity a1 = _part.Annotations.NewAssociativity();
            a1.FirstObject = e1;
            a1.SecondObject = null;
            a1.ObjectView = view;
            a1.PickPoint = MidpointOfObject(e1);
            a1.PointOption = NXOpen.Annotations.AssociativityPointOption.OnCurve;
            a1.LineOption = NXOpen.Annotations.AssociativityLineOption.None;
            ddd.SetAssociativity(1, new NXOpen.Annotations.Associativity[] { a1 });

            NXOpen.Annotations.Dimension dim =
                _part.Dimensions.CreateDiameterDimension(ddd, new Point3d(posx, posy, 0.0));
            try { dim.SetName(dimName); } catch { }

            // Force 2-decimal NOMINAL display so mid-tolerance values (99.96, 80.05)
            // are not rounded to 100 / 80 by NX's default 0-decimal precision.
            // NX 12 exposes these directly on Dimension (no DimensionStyle API yet).
            try
            {
                dim.NominalDecimalPlaces = 2;
                dim.MetricNominalDecimalPlaces = 2;
            }
            catch (Exception ep) { Log("precision warn: " + ep.Message); }

            // Bilateral (two-line) tolerance, or the limits-and-fits code when
            // fit= was given (fit supersedes the bilateral form).
            string fitTxt = "";
            if (fit.AnySet)
            {
                string diag = ApplyFitTolerance(dim, fit);
                if (diag.StartsWith("fit parse:")) return ErrJson(diag);
                if (diag.Length > 0) Log("diameter fit warn: " + diag);
                fitTxt = FitEcho(dim);
            }
            else
            {
                try
                {
                    NXOpen.Annotations.ILinearTolerance ltObj = (NXOpen.Annotations.ILinearTolerance)dim;
                    NXOpen.Annotations.LinearTolerance lt = ltObj.GetTolerance();
                    lt.ToleranceType = NXOpen.Annotations.ToleranceType.BilateralTwoLines;
                    lt.SetUpperToleranceMm(new NXOpen.Annotations.Value(upper, null, 0));
                    lt.SetLowerToleranceMm(new NXOpen.Annotations.Value(lower, null, 0));
                    ltObj.SetTolerance(lt);
                }
                catch (Exception et) { Log("diameter tolerance warn: " + et.Message); }

                // Tolerance decimals must be set AFTER the bilateral tolerance is
                // applied, otherwise the LinearTolerance assignment resets them to 0.
                try
                {
                    dim.ToleranceDecimalPlaces = 1;
                    dim.MetricToleranceDecimalPlaces = 1;
                }
                catch (Exception ep) { Log("tol precision warn: " + ep.Message); }
            }

            try { ForceUpdateSheet(sheet); } catch { }

            string jid = ""; try { jid = dim.JournalIdentifier; } catch { }
            double computed = 0.0; try { computed = dim.ComputedSize; } catch { }
            if (fitTxt.Length > 0)
            {
                string shaft = "";
                try
                {
                    // shaft deviations in pair mode hit the same NX12 table
                    // gap - symbols only (see FitCalcEcho comment)
                    
                }
                catch { }
                return OkJson("dimension", jid,
                    "created diameter dim name=" + dimName
                    + " value=" + F(computed) + " " + fitTxt
                    + FitCalcEcho(dim, fit.Code, upper, lower) + shaft);
            }
            return OkJson("dimension", jid,
                "created diameter dim name=" + dimName
                + " value=" + F(computed) + " tol=+" + F(upper) + "/" + F(lower));
        }
        catch (Exception e)
        {
            return ErrJson("create_diameter_dimension failed: " + e.Message);
        }
    }

    // Straight curves visible in a drafting view. The section/silhouette
    // geometry of a drafting view comes back as NXOpen.Drawings.DraftingCurve
    // objects (NOT NXOpen.Line - caught live 2026-11-20: the NXOpen
    // DraftingView.AskVisibleObjects() returned 43 DraftingCurve + 1 Body and
    // zero Lines for a shaft section view). UF VIEW_ask_visible_objects is the
    // enumeration route; geometry endpoints are derived by evaluating the
    // curve via UF MODL_ask_curve_props at its parameter extremes (the param
    // scale is corrected with the arc-length echo so it works whether or not
    // the parameter is normalized).
    private struct ViewCurveSpec
    {
        public DraftingCurve Obj;
        public Point3d P0, P1;
        public double Len;
        public string Kind;
    }

    private static bool TryCurveSpec(DraftingCurve dc, out ViewCurveSpec s)
    {
        s = new ViewCurveSpec();
        s.Obj = dc;
        try
        {
            string kind = "";
            try { kind = dc.GetDraftingCurveInfo().CurveType.ToString(); } catch { }
            s.Kind = kind;
            double L = dc.GetLength();
            if (L < 1e-9) return false;

            NXOpen.UF.UFSession uf = NXOpen.UF.UFSession.GetUFSession();
            double[] pt = new double[3], tan = new double[3], nor = new double[3], bis = new double[3];
            double alen = 0.0, curv = 0.0;

            uf.Modl.AskCurveProps(dc.Tag, 1.0, pt, tan, nor, bis, out alen, out curv);
            double s1 = Math.Abs(alen);
            double k = (s1 > 1e-9) ? L / s1 : 1.0; // param ∝ arc length correction

            double[] p0 = new double[3], p1 = new double[3], pm = new double[3];
            uf.Modl.AskCurveProps(dc.Tag, 0.0, pt, tan, nor, bis, out alen, out curv);
            p0[0] = pt[0]; p0[1] = pt[1]; p0[2] = pt[2];
            uf.Modl.AskCurveProps(dc.Tag, 1.0 * k, pt, tan, nor, bis, out alen, out curv);
            p1[0] = pt[0]; p1[1] = pt[1]; p1[2] = pt[2];
            uf.Modl.AskCurveProps(dc.Tag, 0.5 * k, pt, tan, nor, bis, out alen, out curv);
            pm[0] = pt[0]; pm[1] = pt[1]; pm[2] = pt[2];

            // straight only: param midpoint must sit on the chord midpoint
            double dev = Math.Sqrt(Math.Pow(pm[0] - (p0[0] + p1[0]) / 2.0, 2)
                                 + Math.Pow(pm[1] - (p0[1] + p1[1]) / 2.0, 2)
                                 + Math.Pow(pm[2] - (p0[2] + p1[2]) / 2.0, 2));
            if (dev > 1e-3 * L) return false;

            s.P0 = new Point3d(p0[0], p0[1], p0[2]);
            s.P1 = new Point3d(p1[0], p1[1], p1[2]);
            s.Len = L;
            return true;
        }
        catch { return false; }
    }

    private static void AddViewCurve(Tag t, List<ViewCurveSpec> res, HashSet<string> seen)
    {
        try
        {
            DraftingCurve dc = NXOpen.Utilities.NXObjectManager.Get(t) as DraftingCurve;
            if (dc == null || !seen.Add(t.ToString())) return;
            ViewCurveSpec s;
            if (!TryCurveSpec(dc, out s)) return;
            res.Add(s);
        }
        catch { }
    }

    private static List<ViewCurveSpec> ViewCurvesOf(DraftingView view)
    {
        List<ViewCurveSpec> res = new List<ViewCurveSpec>();
        HashSet<string> seen = new HashSet<string>();
        try
        {
            NXOpen.UF.UFSession ufv = NXOpen.UF.UFSession.GetUFSession();
            int nInd = 0, nDep = 0;
            Tag[] ind = null, dep = null;
            ufv.View.AskVisibleObjects(view.Tag, out nInd, out ind, out nDep, out dep);
            if (ind != null) foreach (Tag t in ind) AddViewCurve(t, res, seen);
            if (dep != null) foreach (Tag t in dep) AddViewCurve(t, res, seen);
        }
        catch (Exception e) { Log("viewcurves UF warn: " + e.Message); }
        if (res.Count == 0)
        {
            try
            {
                foreach (DisplayableObject dob in view.AskVisibleObjects())
                {
                    DraftingCurve dc = dob as DraftingCurve;
                    if (dc == null || !seen.Add(dc.Tag.ToString())) continue;
                    ViewCurveSpec s;
                    if (!TryCurveSpec(dc, out s)) continue;
                    res.Add(s);
                }
            }
            catch (Exception e) { Log("viewcurves NXOpen warn: " + e.Message); }
        }
        return res;
    }

    // nx_create_cylindrical_dimension <view_id> <body_id> <face_index|-1=all> <pos_x> <pos_y> [upper=0.1] [lower=-0.1] [name]
    //   + option tokens: fit=<code> [fitshow=...]   (same semantics as nx_create_diameter_dimension)
    //                    lines=<i1>,<i2>            explicit view-curve pair (nx_list_view_curves indices),
    //                                               single-face mode only - overrides automatic matching
    // Cylindrical (圆柱式) diameter dimension - the SECTION-view form: a linear
    // distance between the TWO silhouette lines with a Ø prefix (GB/ISO style,
    // 图二), not a leader-style diameter callout.
    // CREATION RECIPE - journal-verified 2026-11-20 (user-recorded C# journal,
    // Desktop/test.cs): NX records the RAPID builder, not the legacy factory -
    //   Dimensions.CreateRapidDimensionBuilder(null)
    //   builder.Measurement.Method = MeasurementMethod.Cylindrical
    //   builder.FirstAssociativity.SetValue(draftingCurve, baseView, pointOnCurve)
    //   builder.SecondAssociativity.SetValue(draftingCurve, baseView, pointOnCurve)
    //   builder.Origin.SetAssociativeOrigin(Drag) + Origin.SetValue(null,null,sheetPt)
    //   builder.Commit()
    // The legacy Dimensions.CreateCylindricalDimension(DimensionData, Point3d)
    // route either crashes NX ("内存访问违例", single face association) or
    // measures garbage (value=7.937 on any face, live 2026-11-20) - do not use.
    // Curve objects: NXOpen.Drawings.DraftingCurve (section/silhouette curves of
    // the view; enumerated via UF VIEW_ask_visible_objects, see ViewCurvesOf).
    // PAIR MATCHING: the AI passes face_index; the loader derives radius R and
    // axis length L from the face's boundary circles (UF ask_arc_data) and
    // matches the parallel equal-length view-curve pair whose perpendicular
    // separation implies the view scale s = sep/(2R). The TRUE scale is shared
    // by every cylinder of the shaft, so the matcher runs over ALL cylindrical
    // faces and the consensus scale (supported by the most distinct faces) wins
    // - orientation-free and truncation-tolerant (the Ø100 silhouette measures
    // 18.7 against a 20 mm axis because the R5 slot cuts into it).
    // face_index=-1 creates one dim per cylindrical face in one call (batch,
    // auto-staggered left of the view; the AI can nx_move_annotation after).
    private static string CreateCylindricalDim(string[] parts)
    {
        if (parts.Length < 6)
            return ErrJson("usage: nx_create_cylindrical_dimension <view_id> <body_id> <face_index|-1=all> <pos_x> <pos_y> [upper=0.1] [lower=-0.1] [name] [fit=...] [fitshow=...] [lines=<i1>,<i2>]");
        try
        {
            _session = Session.GetSession();
            if (_part == null) return ErrJson("no active part; run nx_create_part first");

            DrawingSheet sheet;
            DraftingView view = ResolveViewAnySheet(parts[1].Trim(), out sheet);
            try { sheet.Open(); } catch { }

            Body body = ResolveBody(parts[2].Trim());
            Face[] faces = body.GetFaces();
            int fi = int.Parse(parts[3], CultureInfo.InvariantCulture);
            bool batch = (fi == -1);
            if (!batch && (fi < 0 || fi >= faces.Length))
                return ErrJson("face_index out of range: " + fi + " (have " + faces.Length + "; -1 = every cylindrical face)");

            double posx = D(parts[4]);
            double posy = D(parts[5]);
            double upper = PlainArg(parts, 6).Length > 0 ? D(PlainArg(parts, 6)) : 0.1;
            double lower = PlainArg(parts, 7).Length > 0 ? D(PlainArg(parts, 7)) : -0.1;
            string dimName = PlainArg(parts, 8).Length > 0 ? PlainArg(parts, 8).Trim() : "MCP_CYLINDRICAL";

            // Option tokens after the positionals: fit=<code> [fitshow=...] [lines=i1,i2]
            FitToleranceOpts fit = new FitToleranceOpts();
            string linesTok = "";
            for (int i = 1; i < parts.Length; i++)
            {
                string t = parts[i];
                if (t.StartsWith("fit=", StringComparison.OrdinalIgnoreCase)) fit.Code = t.Substring(4).Trim();
                else if (t.StartsWith("fitshow=", StringComparison.OrdinalIgnoreCase)) fit.Show = t.Substring(8).Trim();
                else if (t.StartsWith("lines=", StringComparison.OrdinalIgnoreCase)) linesTok = t.Substring(6).Trim();
            }
            string fitErr = ValidateFitOpts(fit);
            if (fitErr != null) return ErrJson("fit parse: " + fitErr);

            // The view's straight curves (silhouettes, section edges) - the
            // objects interactive cylindrical dims associate to.
            List<ViewCurveSpec> vcurves = ViewCurvesOf(view);
            if (vcurves.Count < 2)
                return ErrJson("view has " + vcurves.Count + " straight curves; need 2 for a cylindrical dim");

            // ---- candidate silhouette pairs for EVERY cylindrical face ----
            // (the consensus scale needs votes from all of them, not only the
            // requested one)
            // axis symmetry reference: turned parts are symmetric about the
            // view's Y center, and a cylinder's silhouette pair sits on
            // OPPOSITE sides of it - same-side line pairs (e.g. two section
            // edges stacked above the axis) are not silhouette pairs
            double cMinY = double.MaxValue, cMaxY = double.MinValue;
            foreach (ViewCurveSpec sp in vcurves)
            {
                cMinY = Math.Min(cMinY, Math.Min(sp.P0.Y, sp.P1.Y));
                cMaxY = Math.Max(cMaxY, Math.Max(sp.P0.Y, sp.P1.Y));
            }
            double axisY = (cMinY + cMaxY) / 2.0;
            List<int> cylFaces = new List<int>();
            Dictionary<int, List<int[]>> cand = new Dictionary<int, List<int[]>>();
            Dictionary<int, List<double>> candS = new Dictionary<int, List<double>>();
            for (int f = 0; f < faces.Length; f++)
            {
                string ft = ""; try { ft = faces[f].SolidFaceType.ToString(); } catch { }
                if (ft != "Cylindrical" && ft != "Cylinder") continue;
                double rr, aa;
                if (!FaceRadiusAxis(faces[f], out rr, out aa)) continue;
                List<int[]> pc = new List<int[]>();
                List<double> ps = new List<double>();
                CollectSilhouettePairs(vcurves, rr, aa, axisY, pc, ps);
                cylFaces.Add(f);
                cand[f] = pc;
                candS[f] = ps;
            }
            if (!batch && !cylFaces.Contains(fi))
                return ErrJson("face " + fi + " is not a usable cylinder (no cylindrical type or no circular boundaries)"
                    + " - cylindrical nx_list_faces indices: " + string.Join(",", cylFaces));
            if (cylFaces.Count == 0)
                return ErrJson("body has no cylindrical faces");

            // ---- pick the pair per target face ----
            Dictionary<int, int[]> chosen = new Dictionary<int, int[]>();
            double consensusScale = -1.0;
            if (linesTok.Length > 0)
            {
                if (batch)
                    return ErrJson("lines= override works in single-face mode only");
                string[] ls = linesTok.Split(',');
                int li1, li2;
                if (ls.Length != 2 || !int.TryParse(ls[0].Trim(), out li1) || !int.TryParse(ls[1].Trim(), out li2)
                    || li1 < 0 || li1 >= vcurves.Count || li2 < 0 || li2 >= vcurves.Count)
                    return ErrJson("lines= parse: need two 0-based indices < " + vcurves.Count + ", got '" + linesTok + "'");
                chosen[fi] = new int[] { li1, li2 };
            }
            else
            {
                // consensus view scale: the scale value supported by candidate
                // pairs of the most DISTINCT faces (1% relative bucket)
                double bestS = -1.0;
                int bestScore = -1;
                foreach (int f in cylFaces)
                    for (int c = 0; c < candS[f].Count; c++)
                    {
                        double s0 = candS[f][c];
                        HashSet<int> voters = new HashSet<int>();
                        foreach (int g in cylFaces)
                            for (int d = 0; d < candS[g].Count; d++)
                                if (Math.Abs(candS[g][d] - s0) <= 0.01 * s0) voters.Add(g);
                        if (voters.Count > bestScore) { bestScore = voters.Count; bestS = s0; }
                    }
                if (bestS <= 0)
                    return ErrJson("no candidate silhouette pairs in this view - pass lines=<i1>,<i2> from nx_list_view_curves");
                string amb = "";
                foreach (int f in cylFaces)
                {
                    List<int> at = new List<int>();
                    for (int c = 0; c < candS[f].Count; c++)
                        if (Math.Abs(candS[f][c] - bestS) <= 0.01 * bestS) at.Add(c);
                    if (at.Count >= 1)
                    {
                        // a same-scale mixed pair (silhouette + section edge)
                        // measures the SAME diameter, so any pick is benign;
                        // prefer the silhouette+silhouette pair for style
                        int pick = at[0];
                        foreach (int c in at)
                            if (vcurves[cand[f][c][0]].Kind == "SilhouetteCurve"
                                && vcurves[cand[f][c][1]].Kind == "SilhouetteCurve") { pick = c; break; }
                        chosen[f] = cand[f][pick];
                    }
                }
                if (!batch && !chosen.ContainsKey(fi))
                    return ErrJson("no unique silhouette pair for face " + fi + " at consensus scale " + F(bestS)
                        + (amb.Length > 0 ? " (ambiguous: " + amb.Trim() + ")" : "")
                        + " - pass lines=<i1>,<i2> from nx_list_view_curves to override");
                consensusScale = bestS;
            }

            // ---- create (RapidDimensionBuilder recipe, see header) ----
            List<string> echoes = new List<string>();
            List<string> jids = new List<string>();
            // batch placement: stagger left of the drawn geometry. Curve coords
            // are VIEW-LOCAL and DraftingView.Origin is NOT the sheet anchor
            // (live: it read (-26.9,0) for a centered view). Calibration:
            //   scale  = the CONSENSUS scale (local mm per model mm - already
            //            proven by every measured diameter)
            //   offset = the view BORDER rectangle center (sheet coords,
            //            UF_DRAW_ask_view_borders) aligned with the local
            //            bbox center - verified live: local x=0 mapped to
            //            sheet 176.4 and the Ø20 face sits at exactly that
            //            sheet x in the exported PDF. The border is wider
            //            than the geometry, so border EDGES are unusable;
            //            the center still tracks the view placement.
            double minX = double.MaxValue, maxX = double.MinValue;
            double minY = double.MaxValue, maxY = double.MinValue;
            foreach (ViewCurveSpec sp in vcurves)
            {
                minX = Math.Min(minX, Math.Min(sp.P0.X, sp.P1.X));
                maxX = Math.Max(maxX, Math.Max(sp.P0.X, sp.P1.X));
                minY = Math.Min(minY, Math.Min(sp.P0.Y, sp.P1.Y));
                maxY = Math.Max(maxY, Math.Max(sp.P0.Y, sp.P1.Y));
            }
            double calScale = 1.0, calX0 = 0.0, calY0 = 0.0;
            bool calibrated = false;
            try
            {
                double[] brd = new double[4];
                NXOpen.UF.UFSession.GetUFSession().Draw.AskViewBorders(view.Tag, brd);
                if (brd[2] > brd[0] && brd[3] > brd[1] && maxX > minX && maxY > minY)
                {
                    double bcx = (brd[0] + brd[2]) / 2.0;
                    double bcy = (brd[1] + brd[3]) / 2.0;
                    double lcx = (minX + maxX) / 2.0;
                    double lcy = (minY + maxY) / 2.0;
                    // sheet = borderCenter + (local - localCenter) * scale
                    calScale = 1.0; // replaced below with the consensus scale
                    calX0 = bcx - lcx; // sheet = calX0 + local * calScale
                    calY0 = bcy - lcy;
                    calibrated = true;
                }
            }
            catch (Exception ec) { Log("cyl border calib warn: " + ec.Message); }
            if (calibrated && consensusScale > 0) calScale = consensusScale;
            int k = 0;
            // create for the TARGET faces only - candidates/consensus run over
            // all cylindrical faces, but single mode must not touch others
            // (live bug 2026-11-21: a single-face call created every face's dim)
            List<int> targets = batch ? cylFaces : new List<int> { fi };
            foreach (int f in targets)
            {
                if (!chosen.ContainsKey(f)) continue;
                ViewCurveSpec sp1 = vcurves[chosen[f][0]];
                ViewCurveSpec sp2 = vcurves[chosen[f][1]];
                double ox = posx, oy = posy;
                if (batch)
                {
                    if (calibrated)
                    {
                        // stagger just left of the GEOMETRY bounding box - the
                        // view border rectangle is much wider than the drawn
                        // geometry, which pushed the dims ~110 mm away with
                        // page-long extension lines (live 2026-11-21)
                        oy = calY0 + ((CylCurveMidY(sp1) + CylCurveMidY(sp2)) / 2.0) * calScale;
                        ox = calX0 + minX * calScale - 12.0 - 28.0 * k;
                    }
                    else { ox = posx; oy = posy; }
                    k++;
                }

                NXOpen.Annotations.Dimension dim = CommitCylDim(view, sp1, sp2, ox, oy);
                string nm = batch ? (dimName + "_f" + f) : dimName;
                try { dim.SetName(nm); } catch { }

                // Same precision handling as the diameter dim: 2-decimal NOMINAL
                // so mid-tolerance values (99.96, 80.05) are not rounded.
                try
                {
                    dim.NominalDecimalPlaces = 2;
                    dim.MetricNominalDecimalPlaces = 2;
                }
                catch (Exception ep) { Log("precision warn: " + ep.Message); }

                string fitTxt = "";
                if (fit.AnySet)
                {
                    string diag = ApplyFitTolerance(dim, fit);
                    if (diag.StartsWith("fit parse:")) return ErrJson(diag);
                    if (diag.Length > 0) Log("cylindrical fit warn: " + diag);
                    fitTxt = FitEcho(dim);
                }
                else
                {
                    try
                    {
                        NXOpen.Annotations.ILinearTolerance ltObj = (NXOpen.Annotations.ILinearTolerance)dim;
                        NXOpen.Annotations.LinearTolerance lt = ltObj.GetTolerance();
                        lt.ToleranceType = NXOpen.Annotations.ToleranceType.BilateralTwoLines;
                        lt.SetUpperToleranceMm(new NXOpen.Annotations.Value(upper, null, 0));
                        lt.SetLowerToleranceMm(new NXOpen.Annotations.Value(lower, null, 0));
                        ltObj.SetTolerance(lt);
                    }
                    catch (Exception et) { Log("cylindrical tolerance warn: " + et.Message); }

                    // Tolerance decimals must be set AFTER the bilateral tolerance
                    // is applied, otherwise the assignment resets them to 0.
                    try
                    {
                        dim.ToleranceDecimalPlaces = 1;
                        dim.MetricToleranceDecimalPlaces = 1;
                    }
                    catch (Exception ep) { Log("tol precision warn: " + ep.Message); }
                }

                try { ForceUpdateSheet(sheet); } catch { }

                string jid = ""; try { jid = dim.JournalIdentifier; } catch { }
                double computed = 0.0; try { computed = dim.ComputedSize; } catch { }
                jids.Add(jid);
                string line = "f" + f + " name=" + nm + " value=" + F(computed);
                if (fitTxt.Length > 0) line += " " + fitTxt + FitCalcEcho(dim, fit.Code, upper, lower);
                else line += " tol=+" + F(upper) + "/" + F(lower);
                echoes.Add(line);
            }
            if (jids.Count == 0)
                return ErrJson("nothing created: no face got a unique consensus-scale pair"
                    + " - pass lines=<i1>,<i2> per face (single mode) or check the view");
            string calInfo = "";
            try
            {
                double[] brdX = new double[4];
                NXOpen.UF.UFSession.GetUFSession().Draw.AskViewBorders(view.Tag, brdX);
                calInfo = " brd=[" + F(brdX[0]) + "," + F(brdX[1]) + "," + F(brdX[2]) + "," + F(brdX[3]) + "]"
                    + " local=[" + F(minX) + "," + F(minY) + "," + F(maxX) + "," + F(maxY) + "]"
                    + " cal(s=" + F(calScale) + ",x0=" + F(calX0) + ",y0=" + F(calY0) + ",ok=" + calibrated + ")";
            }
            catch { }
            return OkJson("dimension", string.Join(",", jids), "created " + jids.Count
                + " cylindrical dim(s): " + string.Join(" | ", echoes) + calInfo);
        }
        catch (Exception e)
        {
            return ErrJson("create_cylindrical_dimension failed: " + e.Message);
        }
    }

    // radius + axis length of a cylindrical face from its circular boundaries
    // (an Edge cannot cast to NXOpen.Arc - CS0039, caught live 2026-11-20 - so
    // UF ask_arc_data does the work; slot/seam edges are skipped)
    private static bool FaceRadiusAxis(Face face, out double radius, out double axisLen)
    {
        radius = -1.0; axisLen = 0.0;
        double c1x = 0, c1y = 0, c1z = 0;
        bool hasC1 = false;
        try
        {
            NXOpen.UF.UFSession ufs = NXOpen.UF.UFSession.GetUFSession();
            foreach (Edge fe in face.GetEdges())
            {
                try
                {
                    NXOpen.UF.UFCurve.Arc ad;
                    ufs.Curve.AskArcData(fe.Tag, out ad);
                    if (radius < 0) radius = ad.radius;
                    if (!hasC1)
                    {
                        c1x = ad.arc_center[0]; c1y = ad.arc_center[1]; c1z = ad.arc_center[2];
                        hasC1 = true;
                    }
                    else
                    {
                        double dd = Math.Sqrt(Math.Pow(ad.arc_center[0] - c1x, 2)
                                            + Math.Pow(ad.arc_center[1] - c1y, 2)
                                            + Math.Pow(ad.arc_center[2] - c1z, 2));
                        if (dd > axisLen) axisLen = dd;
                    }
                }
                catch { }
            }
        }
        catch { }
        return (radius > 0 && axisLen > 0 && hasC1);
    }

    // parallel + equal-length view-curve pairs whose separation implies a
    // plausible view scale; the silhouette-length ceiling (silhouettes can
    // only be SHORTER than the section, e.g. cut by slots) kills absurd scales
    private static void CollectSilhouettePairs(List<ViewCurveSpec> vcurves,
        double radius, double axisLen, double axisY, List<int[]> pairs, List<double> scales)
    {
        for (int i = 0; i < vcurves.Count; i++)
            for (int j = i + 1; j < vcurves.Count; j++)
            {
                Point3d qa1 = vcurves[i].P0, qa2 = vcurves[i].P1;
                Point3d qb1 = vcurves[j].P0, qb2 = vcurves[j].P1;
                double v1x = qa2.X - qa1.X, v1y = qa2.Y - qa1.Y;
                double v2x = qb2.X - qb1.X, v2y = qb2.Y - qb1.Y;
                double l1 = Math.Sqrt(v1x * v1x + v1y * v1y);
                double l2 = Math.Sqrt(v2x * v2x + v2y * v2y);
                if (l1 < 1e-6 || l2 < 1e-6) continue;
                double cross = Math.Abs(v1x * v2y - v1y * v2x) / (l1 * l2); // sin of angle
                if (cross > 0.02) continue;                                  // parallel
                if (Math.Abs(l1 - l2) > 0.02 * Math.Max(l1, l2)) continue;   // equal length
                double mx = (qb1.X + qb2.X) / 2.0 - (qa1.X + qa2.X) / 2.0;
                double my = (qb1.Y + qb2.Y) / 2.0 - (qa1.Y + qa2.Y) / 2.0;
                double ux = -v1y / l1, uy = v1x / l1;                        // unit normal
                double sep = Math.Abs(mx * ux + my * uy);
                // axis symmetry: the pair must sit on OPPOSITE sides of the
                // view's Y center (turned parts are symmetric about the axis)
                double midYi = (qa1.Y + qa2.Y) / 2.0;
                double midYj = (qb1.Y + qb2.Y) / 2.0;
                if (Math.Abs((midYi - axisY) + (midYj - axisY)) > 0.05 * sep) continue;
                double scale = sep / (2.0 * radius);
                if (scale < 0.05 || scale > 20.0) continue;
                if (l1 > axisLen * scale * 1.02 + 1e-6) continue;            // silhouette ceiling
                pairs.Add(new int[] { i, j });
                scales.Add(scale);
            }
    }

    private static double CylCurveMidY(ViewCurveSpec sp)
    {
        return (sp.P0.Y + sp.P1.Y) / 2.0;
    }

    // ONE cylindrical dimension via the RapidDimensionBuilder recipe recorded
    // by NX itself (2026-11-20 journal) - mirrors the user's interactive
    // placement line by line (Measurement.Method=Cylindrical, two curve
    // associativities with on-curve pick points, Drag origin at a sheet point)
    private static NXOpen.Annotations.Dimension CommitCylDim(DraftingView view,
        ViewCurveSpec sp1, ViewCurveSpec sp2, double posx, double posy)
    {
        Point3d mid1 = new Point3d((sp1.P0.X + sp1.P1.X) / 2.0, (sp1.P0.Y + sp1.P1.Y) / 2.0, (sp1.P0.Z + sp1.P1.Z) / 2.0);
        Point3d mid2 = new Point3d((sp2.P0.X + sp2.P1.X) / 2.0, (sp2.P0.Y + sp2.P1.Y) / 2.0, (sp2.P0.Z + sp2.P1.Z) / 2.0);

        NXOpen.Annotations.Dimension nullDim = null;
        NXOpen.Annotations.RapidDimensionBuilder b = _part.Dimensions.CreateRapidDimensionBuilder(nullDim);

        b.Origin.SetInferRelativeToGeometry(false);
        b.Origin.Anchor = NXOpen.Annotations.OriginBuilder.AlignmentPosition.MidCenter;

        b.Measurement.Method = NXOpen.Annotations.DimensionMeasurementBuilder.MeasurementMethod.Cylindrical;
        b.Measurement.Direction = null;
        b.Measurement.DirectionView = null;

        b.FirstAssociativity.SetValue(sp1.Obj, view, mid1);
        b.Measurement.PartOccurrence = null;
        b.SecondAssociativity.SetValue(sp2.Obj, view, mid2);
        b.Measurement.PartOccurrence = null;

        b.Origin.Plane.PlaneMethod = NXOpen.Annotations.PlaneBuilder.PlaneMethodType.XyPlane;
        b.Origin.SetInferRelativeToGeometry(false);

        NXOpen.Annotations.Annotation.AssociativeOriginData ao = new NXOpen.Annotations.Annotation.AssociativeOriginData();
        ao.OriginType = NXOpen.Annotations.AssociativeOriginType.Drag;
        ao.View = null;
        ao.ViewOfGeometry = null;
        ao.PointOnGeometry = null;
        ao.VertAnnotation = null;
        ao.VertAlignmentPosition = NXOpen.Annotations.AlignmentPosition.TopLeft;
        ao.HorizAnnotation = null;
        ao.HorizAlignmentPosition = NXOpen.Annotations.AlignmentPosition.TopLeft;
        ao.AlignedAnnotation = null;
        ao.DimensionLine = 0;
        ao.AssociatedView = null;
        ao.AssociatedPoint = null;
        ao.OffsetAnnotation = null;
        ao.OffsetAlignmentPosition = NXOpen.Annotations.AlignmentPosition.TopLeft;
        ao.XOffsetFactor = 0.0;
        ao.YOffsetFactor = 0.0;
        ao.StackAlignmentPosition = NXOpen.Annotations.StackAlignmentPosition.Above;
        b.Origin.SetAssociativeOrigin(ao);

        b.Origin.Origin.SetValue(null, null, new Point3d(posx, posy, 0.0));
        b.Origin.SetInferRelativeToGeometry(false);

        NXOpen.NXObject nobj = b.Commit();
        b.Destroy();
        return (NXOpen.Annotations.Dimension)nobj;
    }

    // nx_list_view_curves <view_id>
    // Lists the STRAIGHT lines of a drafting view (silhouettes, section curves,
    // center lines) in 0-based index order, with sheet-space endpoints. This is
    // the addressing space behind nx_create_cylindrical_dimension lines=<i1>,<i2>
    // and the debugging aid when the automatic silhouette matching rejects.
    // Read-only, no annotation is created.
    private static void CountType(Tag t, Dictionary<string, int> types)
    {
        try
        {
            NXOpen.TaggedObject o = NXOpen.Utilities.NXObjectManager.Get(t);
            string tn = (o == null) ? "null" : o.GetType().Name;
            if (types.ContainsKey(tn)) types[tn]++;
            else types[tn] = 1;
        }
        catch { types["unresolvable"] = types.ContainsKey("unresolvable") ? types["unresolvable"] + 1 : 1; }
    }

    private static string ListViewCurves(string[] parts)
    {
        if (parts.Length < 2)
            return ErrJson("usage: nx_list_view_curves <view_id>");
        try
        {
            _session = Session.GetSession();
            if (_part == null) return ErrJson("no active part; run nx_create_part first");

            DrawingSheet sheet;
            DraftingView view = ResolveViewAnySheet(parts[1].Trim(), out sheet);
            try { sheet.Open(); } catch { }

            StringBuilder sb = new StringBuilder();
            sb.Append("{\"ok\":true,\"view\":\"").Append(Esc(view.JournalIdentifier)).Append("\",\"lines\":[");

            // diagnostic: what does the view actually contain (type histogram
            // over everything UF returns)? live debugging 2026-11-20.
            Dictionary<string, int> types = new Dictionary<string, int>();
            try
            {
                NXOpen.UF.UFSession ufd = NXOpen.UF.UFSession.GetUFSession();
                int nI = 0, nD = 0; Tag[] tI = null, tD = null;
                ufd.View.AskVisibleObjects(view.Tag, out nI, out tI, out nD, out tD);
                sb.Insert(0, "");
                types["_uf_independent"] = nI;
                types["_uf_dependent"] = nD;
                if (tI != null) foreach (Tag tt in tI) CountType(tt, types);
                if (tD != null) foreach (Tag tt in tD) CountType(tt, types);
            }
            catch (Exception ex) { types["_uf_err"] = 1; Log("listviewcurves diag: " + ex.Message); }

            int i = 0;
            foreach (ViewCurveSpec sp in ViewCurvesOf(view))
            {
                double x1 = sp.P0.X, y1 = sp.P0.Y;
                double x2 = sp.P1.X, y2 = sp.P1.Y;
                if (i > 0) sb.Append(",");
                sb.Append("{\"i\":").Append(i)
                  .Append(",\"x1\":").Append(x1.ToString("0.###", CultureInfo.InvariantCulture))
                  .Append(",\"y1\":").Append(y1.ToString("0.###", CultureInfo.InvariantCulture))
                  .Append(",\"x2\":").Append(x2.ToString("0.###", CultureInfo.InvariantCulture))
                  .Append(",\"y2\":").Append(y2.ToString("0.###", CultureInfo.InvariantCulture))
                  .Append(",\"len\":").Append(sp.Len.ToString("0.###", CultureInfo.InvariantCulture));
                if (sp.Kind.Length > 0) sb.Append(",\"kind\":\"").Append(sp.Kind).Append("\"");
                sb.Append("}");
                i++;
            }
            sb.Append("],\"count\":").Append(i);
            try
            {
                sb.Append(",\"view_origin\":[")
                  .Append(view.Origin.X.ToString("0.###", CultureInfo.InvariantCulture)).Append(",")
                  .Append(view.Origin.Y.ToString("0.###", CultureInfo.InvariantCulture)).Append("]");
            }
            catch { }
            foreach (KeyValuePair<string, int> kv in types)
                sb.Append(",\"").Append(kv.Key).Append("\":").Append(kv.Value);
            sb.Append("}");
            return sb.ToString();
        }
        catch (Exception e)
        {
            return ErrJson("list_view_curves failed: " + e.Message);
        }
    }

    // nx_create_radius_dimension <view_id> <body_id> <edge_index> <pos_x> <pos_y> [name]
    // For fillets and arcs; a linear dimension cannot express a radius.
    private static string CreateRadiusDimension(string[] parts)
    {
        if (parts.Length < 6)
            return ErrJson("usage: nx_create_radius_dimension <view_id> <body_id> <edge_index> <pos_x> <pos_y> [name]");
        try
        {
            _session = Session.GetSession();
            if (_part == null) return ErrJson("no active part; run nx_create_part first");

            DrawingSheet sheet;
            DraftingView view = ResolveViewAnySheet(parts[1].Trim(), out sheet);
            try { sheet.Open(); } catch { }

            Body body = ResolveBody(parts[2].Trim());
            Edge[] edges = body.GetEdges();
            int ei = int.Parse(parts[3], CultureInfo.InvariantCulture);
            if (ei < 0 || ei >= edges.Length)
                return ErrJson("edge_index out of range: " + ei + " (have " + edges.Length + ")");
            Edge e1 = edges[ei];

            double posx = D(parts[4]);
            double posy = D(parts[5]);
            string dimName = (parts.Length > 6 && !string.IsNullOrEmpty(parts[6].Trim()))
                ? parts[6].Trim() : "MCP_RADIUS";

            NXOpen.Annotations.DimensionData ddd = _part.Annotations.NewDimensionData();
            NXOpen.Annotations.Associativity a1 = _part.Annotations.NewAssociativity();
            a1.FirstObject = e1;
            a1.SecondObject = null;
            a1.ObjectView = view;
            a1.PickPoint = MidpointOfObject(e1);
            a1.PointOption = NXOpen.Annotations.AssociativityPointOption.OnCurve;
            a1.LineOption = NXOpen.Annotations.AssociativityLineOption.None;
            ddd.SetAssociativity(1, new NXOpen.Annotations.Associativity[] { a1 });

            NXOpen.Annotations.Dimension dim = _part.Dimensions.CreateRadiusDimension(
                ddd, NXOpen.Annotations.RadiusDimensionType.ToCenter,
                new Point3d(posx, posy, 0.0));
            try { dim.SetName(dimName); } catch { }

            try { ForceUpdateSheet(sheet); } catch { }

            string jid = ""; try { jid = dim.JournalIdentifier; } catch { }
            double computed = 0.0; try { computed = dim.ComputedSize; } catch { }
            return OkJson("dimension", jid,
                "created radius dim name=" + dimName + " value=" + F(computed));
        }
        catch (Exception e)
        {
            return ErrJson("create_radius_dimension failed: " + e.Message);
        }
    }

    // nx_export_image <path.png|jpg|jpeg|tif|tiff|gif|bmp|ctif|xwd> [white|original]
    // Captures the CURRENT graphics window to an image via UFDisp.CreateImage
    // (UF_DISP_create_image). The caller positions/fits the view first
    // (nx_fit_view); the whole graphics window is captured. Background
    // defaults to white so the shot drops into a process card (工序卡)
    // without recoloring; format comes from the file extension. Verified by
    // file existence + size read-back (a silent zero-byte file is an error).
    private static string ExportImage(string[] parts)
    {
        if (parts.Length < 2)
            return ErrJson("usage: nx_export_image <path.png|jpg|tif|gif|bmp> [white|original]");
        try
        {
            _session = Session.GetSession();
            if (_part == null) return ErrJson("no active part; run nx_create_part first");

            string path = parts[1].Trim();
            if (string.IsNullOrEmpty(path)) return ErrJson("empty image path");
            string dir = null;
            try { dir = Path.GetDirectoryName(path); } catch { }
            if (!string.IsNullOrEmpty(dir))
            {
                try { Directory.CreateDirectory(dir); } catch { }
            }
            string ext = "";
            try { ext = Path.GetExtension(path).TrimStart('.').ToLowerInvariant(); } catch { }
            NXOpen.UF.UFDisp.ImageFormat fmt;
            switch (ext)
            {
                case "png": fmt = NXOpen.UF.UFDisp.ImageFormat.Png; break;
                case "jpg":
                case "jpeg": fmt = NXOpen.UF.UFDisp.ImageFormat.Jpeg; break;
                case "tif":
                case "tiff": fmt = NXOpen.UF.UFDisp.ImageFormat.Tiff; break;
                case "ctif":
                case "ctiff": fmt = NXOpen.UF.UFDisp.ImageFormat.CompressedTiff; break;
                case "gif": fmt = NXOpen.UF.UFDisp.ImageFormat.Gif; break;
                case "bmp": fmt = NXOpen.UF.UFDisp.ImageFormat.Bmp; break;
                case "xwd": fmt = NXOpen.UF.UFDisp.ImageFormat.Xwd; break;
                default:
                    return ErrJson("unsupported image extension '" + ext
                        + "' (use png/jpg/tiff/gif/bmp/xwd)");
            }
            string bgToken = (parts.Length > 2) ? parts[2].Trim().ToLowerInvariant() : "white";
            NXOpen.UF.UFDisp.BackgroundColor bg;
            if (bgToken == "white") bg = NXOpen.UF.UFDisp.BackgroundColor.White;
            else if (bgToken == "original") bg = NXOpen.UF.UFDisp.BackgroundColor.Original;
            else return ErrJson("background must be white|original: " + parts[2]);

            NXOpen.UF.UFSession uf = NXOpen.UF.UFSession.GetUFSession();
            uf.Disp.CreateImage(path, fmt, bg);
            if (!File.Exists(path))
                return ErrJson("NX reported success but the image file is missing: " + path);
            long len = new FileInfo(path).Length;
            if (len <= 0)
                return ErrJson("image file is empty: " + path);
            return OkJson("image", path, "exported " + len + " bytes");
        }
        catch (Exception e)
        {
            return ErrJson("export_image failed: " + e.Message);
        }
    }

    // nx_export_pdf <path.pdf> [sheet_name]
    // Exports the current display (or a chosen sheet) to PDF.
    // Entry point is PlotManager.CreatePrintPdfbuilder() - note the lowercase 'b'
    // in "Pdfbuilder"; searching for "PdfBuilder" finds nothing and makes PDF
    // export look impossible. Available since NX5.0.1, Windows only.
    private static string ExportPdf(string[] parts)
    {
        if (parts.Length < 2)
            return ErrJson("usage: nx_export_pdf <path.pdf> [sheet_name]");
        try
        {
            _session = Session.GetSession();
            if (_part == null) return ErrJson("no active part; run nx_create_part first");

            string path = parts[1].Trim();
            string dir = null;
            try { dir = Path.GetDirectoryName(path); } catch { }
            if (!string.IsNullOrEmpty(dir))
            {
                try { Directory.CreateDirectory(dir); } catch { }
            }

            // The PDF builder exports the CURRENT DISPLAY. Manually this works because
            // opening a drawing sheet puts NX into the Drafting application; headless
            // we must switch explicitly, otherwise Commit() succeeds but writes nothing.
            try { _session.ApplicationSwitchImmediate("UG_APP_DRAFTING"); }
            catch (Exception ea) { Log("app switch warn: " + ea.Message); }

            // Resolve the sheet to export: sheet_name "ALL" exports every sheet of
            // the part into ONE multi-page PDF (SetSheets takes an array); by name
            // if given, else the current one.
            string want = (parts.Length > 2) ? parts[2].Trim() : "";
            List<NXObject> sheetsToPlot = new List<NXObject>();
            try
            {
                if (!string.IsNullOrEmpty(want) && want.Equals("ALL", StringComparison.OrdinalIgnoreCase))
                {
                    foreach (DrawingSheet s in _part.DrawingSheets.ToArray())
                    {
                        try { s.Open(); } catch { }
                        sheetsToPlot.Add(s);
                    }
                    if (sheetsToPlot.Count == 0) return ErrJson("part has no drawing sheets");
                }
                else
                {
                    DrawingSheet target = null;
                    if (!string.IsNullOrEmpty(want))
                    {
                        foreach (DrawingSheet s in _part.DrawingSheets.ToArray())
                        {
                            string nm = "";
                            try { nm = s.Name; } catch { }
                            if (nm == want) { target = s; break; }
                        }
                    }
                    if (target == null) target = _part.DrawingSheets.CurrentDrawingSheet;
                    if (target != null) { try { target.Open(); } catch { } }
                    if (target != null) sheetsToPlot.Add(target);
                }
            }
            catch { }

            // NX12's PrintPDFBuilder ignores multi-sheet SetSheets (0-page PDF,
            // SelectedSheets has no effect either), so "ALL" loops the sheets and
            // appends one page per Commit - no external PDF library needed.
            if (sheetsToPlot.Count > 1)
            {
                try { if (File.Exists(path)) File.Delete(path); } catch { }
            }
            for (int i = 0; i < sheetsToPlot.Count; i++)
            {
                NXOpen.PrintPDFBuilder pb = _part.PlotManager.CreatePrintPdfbuilder();
                try
                {
                    pb.Filename = path;
                    try { pb.Append = (i > 0); } catch { }
                    // PlotSourceBuilder.SetSheets(NXObject[]) is what actually
                    // selects the sheet to export. Without it Commit() succeeds
                    // but writes no file.
                    try { pb.SourceBuilder.SetSheets(new NXObject[] { sheetsToPlot[i] }); }
                    catch (Exception es) { Log("set sheets warn: " + es.Message); }
                    pb.Commit();
                }
                finally { try { pb.Destroy(); } catch { } }
            }

            bool exists = File.Exists(path);
            long size = 0;
            if (exists) { try { size = new FileInfo(path).Length; } catch { } }
            return OkJson("pdf", path,
                exists ? ("exported " + size + " bytes")
                       : "commit ok but file not found - check NX display state");
        }
        catch (Exception e)
        {
            return ErrJson("export_pdf failed: " + e.Message);
        }
    }

    // nx_measure_distance <obj1> <obj2>
    //   obj spec: BODY_<n> (whole solid) | BODY_<n>:f<i> (face, 0-based
    //   nx_list_faces order) | BODY_<n>:e<i> (edge, 0-based nx_list_edges)
    // legacy form (still accepted): nx_measure_distance <body_id> <edge_i1> <edge_i2>
    // 3D QUERY (no annotation is created) - minimum distance between any
    // two bodies/faces/edges: wall thickness (face-face), opening width
    // (face-face), part-to-fixture clearance (body-body). The NXOpen
    // Measure classes do not expose the measured value, so this uses UFUN
    // UFModl.AskMinimumDist, which returns a real number (UFSf
    // .FindMinimumDistance returned 0 for edge-to-edge - do not use).
    // Strict id resolution: a stale id silently falling back to the first
    // body would report a plausible-but-wrong number. Extended from the
    // original edge-to-edge-only form 2026-11-11.
    private static Tag MeasureResolveObj(string spec, out string what)
    {
        string s = spec.Trim();
        string bodyPart = s, kind = "";
        int ci = s.IndexOf(':');
        if (ci >= 0) { bodyPart = s.Substring(0, ci); kind = s.Substring(ci + 1).Trim(); }
        Body body = ResolveBodyStrict(bodyPart, "object");
        if (kind.Length == 0) { what = bodyPart; return body.Tag; }
        char k = char.ToLowerInvariant(kind[0]);
        int idx;
        if (kind.Length < 2 || (k != 'f' && k != 'e') ||
            !int.TryParse(kind.Substring(1), out idx) || idx < 0)
            throw new Exception("bad object spec '" + s + "' (BODY_1 | BODY_1:f<i> | BODY_1:e<i>)");
        if (k == 'f')
        {
            Face[] faces = body.GetFaces();
            if (idx >= faces.Length)
                throw new Exception("face index out of range: " + idx + " (" + bodyPart + " has " + faces.Length + ")");
            what = bodyPart + ":f" + idx;
            return faces[idx].Tag;
        }
        Edge[] edges = body.GetEdges();
        if (idx >= edges.Length)
            throw new Exception("edge index out of range: " + idx + " (" + bodyPart + " has " + edges.Length + ")");
        what = bodyPart + ":e" + idx;
        return edges[idx].Tag;
    }

    private static string MeasureDistance(string[] parts)
    {
        if (_part == null) return ErrJson("no active part; run nx_create_part first");
        if (_session == null) _session = Session.GetSession();
        NXOpen.UF.UFSession uf = NXOpen.UF.UFSession.GetUFSession();
        double dist = 0.0;
        double[] p1 = new double[3];
        double[] p2 = new double[3];
        Tag t1, t2;
        string d1, d2;
        try
        {
            if (parts.Length == 4)
            {
                // legacy: body + two edge indices
                Body body = ResolveBodyStrict(parts[1].Trim(), "object");
                Edge[] edges = body.GetEdges();
                int i1 = int.Parse(parts[2], CultureInfo.InvariantCulture);
                int i2 = int.Parse(parts[3], CultureInfo.InvariantCulture);
                if (i1 < 0 || i1 >= edges.Length)
                    return ErrJson("edge_index_1 out of range: " + i1 + " (have " + edges.Length + ")");
                if (i2 < 0 || i2 >= edges.Length)
                    return ErrJson("edge_index_2 out of range: " + i2 + " (have " + edges.Length + ")");
                t1 = edges[i1].Tag;
                t2 = edges[i2].Tag;
                d1 = parts[1].Trim() + ":e" + i1;
                d2 = parts[1].Trim() + ":e" + i2;
            }
            else if (parts.Length == 3)
            {
                t1 = MeasureResolveObj(parts[1], out d1);
                t2 = MeasureResolveObj(parts[2], out d2);
            }
            else
                return ErrJson("usage: nx_measure_distance <obj1> <obj2>  (BODY_1 | BODY_1:f<i> | BODY_1:e<i>)" +
                    "  or legacy <body_id> <edge_i1> <edge_i2>");

            uf.Modl.AskMinimumDist(t1, t2, 0, new double[3], 0, new double[3],
                                   out dist, p1, p2);
        }
        catch (Exception e)
        {
            return ErrJson("measure_distance failed: " + e.Message);
        }

        return OkJson(
            "distance", dist.ToString("0.####", CultureInfo.InvariantCulture),
            "min distance=" + F(dist) + " mm  " + d1 + " <-> " + d2 +
            "  p1=(" + F(p1[0]) + "," + F(p1[1]) + "," + F(p1[2])
            + ")  p2=(" + F(p2[0]) + "," + F(p2[1]) + "," + F(p2[2]) + ")");
    }

    // nx_mass_properties [density_kg_m3] [accuracy]
    // 3D QUERY - volume / surface area / centre of gravity / mass of every solid
    // body in the work part. Entry: MeasureManager.NewMassProperties (the NX12
    // .NET wrapper does NOT expose UF_MODL_ask_mass_properties_3, verified via
    // reflection over NXOpen.UF.dll).
    // Mass = measured volume x caller-supplied density (default steel 7830 kg/m^3):
    // MeasureBodies.Mass follows the NX part density default, which is not what a
    // process engineer wants when quoting a specific material.
    // Units pinned to kg / mm / mm^3 through UnitCollection lookups.
    private static string MassProperties(string[] parts)
    {
        try
        {
            _session = Session.GetSession();
            if (_part == null) return ErrJson("no active part; run nx_create_part first");

            double density = 7830.0; // kg/m^3, steel - the everyday process default
            double accuracy = 0.99;
            if (parts.Length > 1 && parts[1].Trim().Length > 0)
            {
                if (!double.TryParse(parts[1].Trim(), NumberStyles.Float, CultureInfo.InvariantCulture, out density))
                    return ErrJson("usage: nx_mass_properties [density_kg_m3] [accuracy]");
            }
            if (parts.Length > 2 && parts[2].Trim().Length > 0)
            {
                if (!double.TryParse(parts[2].Trim(), NumberStyles.Float, CultureInfo.InvariantCulture, out accuracy))
                    return ErrJson("usage: nx_mass_properties [density_kg_m3] [accuracy]");
            }
            if (density <= 0.0) return ErrJson("density must be > 0 (kg/m^3)");
            if (accuracy <= 0.0 || accuracy >= 1.0) accuracy = 0.99;

            // optional trailing "per=1": also report per-body values (multi-cavity
            // dies / multi-operation parts need each solid, not just the sum)
            bool perBody = false;
            for (int i = 3; i < parts.Length; i++)
                if (parts[i].Trim().Equals("per=1", StringComparison.OrdinalIgnoreCase))
                    perBody = true;

            List<Body> solids = new List<Body>();
            foreach (Body b in _part.Bodies.ToArray())
                if (b.IsSolidBody) solids.Add(b);
            if (solids.Count == 0) return ErrJson("no solid bodies in active part");

            Unit massU = null, lenU = null, volU = null;
            try { massU = _part.UnitCollection.FindObject("Kilogram"); } catch { }
            try { lenU = _part.UnitCollection.FindObject("Millimeter"); } catch { }
            try { volU = _part.UnitCollection.FindObject("CubicMillimeter"); } catch { }
            if (massU == null || lenU == null || volU == null)
                return ErrJson("unit lookup failed: mass=" + (massU != null)
                    + " length=" + (lenU != null) + " volume=" + (volU != null));

            MeasureBodies mp = null;
            try
            {
                mp = _part.MeasureManager.NewMassProperties(
                    new Unit[] { massU, lenU, volU }, accuracy, solids.ToArray());
            }
            catch (Exception e3)
            {
                Log("massprops [mass,len,vol] rejected: " + e3.Message);
                // Some NX builds take only [mass, length]; retry that shape.
                try
                {
                    mp = _part.MeasureManager.NewMassProperties(
                        new Unit[] { massU, lenU }, accuracy, solids.ToArray());
                }
                catch (Exception e2)
                {
                    return ErrJson("mass_properties failed: " + e2.Message);
                }
            }

            double volume = mp.Volume;   // mm^3
            double area = mp.Area;       // mm^2
            Point3d cog = mp.Centroid;   // mm
            // kg = kg/m^3 * mm^3 * 1e-9  (1 mm^3 = 1e-9 m^3); mass needs round-trip
            // formatting - the 3-decimal F() would flatten 7.83e-6 to "0".
            double massKg = volume * density * 1e-9;

            string res = "bodies=" + solids.Count
                + "  volume=" + F(volume) + " mm^3"
                + "  area=" + F(area) + " mm^2"
                + "  mass=" + massKg.ToString("R", CultureInfo.InvariantCulture) + " kg"
                + "  (density " + F(density) + " kg/m^3)"
                + "  cog=(" + F(cog.X) + "," + F(cog.Y) + "," + F(cog.Z) + ") mm";

            // per-body array (only when per=1 was passed)
            string perJson = "";
            if (perBody)
            {
                var sbp = new StringBuilder();
                sbp.Append(",\"per_body\":[");
                int idx = 0;
                foreach (Body b in solids)
                {
                    MeasureBodies mb = null;
                    try
                    {
                        try
                        {
                            mb = _part.MeasureManager.NewMassProperties(
                                new Unit[] { massU, lenU, volU }, accuracy, new Body[] { b });
                        }
                        catch
                        {
                            mb = _part.MeasureManager.NewMassProperties(
                                new Unit[] { massU, lenU }, accuracy, new Body[] { b });
                        }
                    }
                    catch (Exception eb)
                    {
                        Log("massprops per-body ERR: " + eb.Message);
                        continue;
                    }
                    double bvol = mb.Volume;
                    double bmass = bvol * density * 1e-9;
                    Point3d bcog = mb.Centroid;
                    string bid = ""; try { bid = b.Name; } catch { }
                    if (string.IsNullOrEmpty(bid)) { try { bid = b.JournalIdentifier; } catch { } }
                    if (idx > 0) sbp.Append(",");
                    sbp.Append("{\"body_id\":\"").Append(Esc(bid)).Append("\"");
                    sbp.Append(",\"volume_mm3\":").Append(bvol.ToString("R", CultureInfo.InvariantCulture));
                    sbp.Append(",\"surface_area_mm2\":").Append(mb.Area.ToString("R", CultureInfo.InvariantCulture));
                    sbp.Append(",\"mass_kg\":").Append(bmass.ToString("R", CultureInfo.InvariantCulture));
                    sbp.Append(",\"cog_x_mm\":").Append(F(bcog.X));
                    sbp.Append(",\"cog_y_mm\":").Append(F(bcog.Y));
                    sbp.Append(",\"cog_z_mm\":").Append(F(bcog.Z));
                    sbp.Append("}");
                    idx++;
                }
                sbp.Append("]");
                perJson = sbp.ToString();
            }

            return "{\"ok\":true"
                + ",\"body_count\":" + solids.Count
                + ",\"volume_mm3\":" + volume.ToString("R", CultureInfo.InvariantCulture)
                + ",\"surface_area_mm2\":" + area.ToString("R", CultureInfo.InvariantCulture)
                + ",\"mass_kg\":" + massKg.ToString("R", CultureInfo.InvariantCulture)
                + ",\"density_kg_m3\":" + density.ToString("R", CultureInfo.InvariantCulture)
                + ",\"cog_x_mm\":" + F(cog.X)
                + ",\"cog_y_mm\":" + F(cog.Y)
                + ",\"cog_z_mm\":" + F(cog.Z)
                + perJson
                + ",\"result\":\"" + Esc(res) + "\"}";
        }
        catch (Exception e)
        {
            return ErrJson("mass_properties failed: " + e.Message);
        }
    }

    // nx_create_centerline
    // Auto centreline for cylindrical/conical faces - very common on shaft drawings.
    // Entry: Part.Annotations.Centerlines.CreateAutomaticCenterlineBuilder().
    // nx_measure_angle <body_id> <edge_index_1> <edge_index_2>
    // 3D QUERY - angle between two STRAIGHT edges of a body. Pure math on the
    // edge direction vectors: MeasureManager.NewAngle exists but reading the
    // value goes through Scalar/CreateEmbedded indirection, and the UF wrapper
    // has no angle measurement either. Fixture/setup work mostly wants the
    // angle between two profile lines, so both the [0,180] angle and its acute
    // complement are reported.
    private static string MeasureAngle(string[] parts)
    {
        if (parts.Length < 4)
            return ErrJson("usage: nx_measure_angle <body_id> <edge_index_1> <edge_index_2>");
        try
        {
            _session = Session.GetSession();
            if (_part == null) return ErrJson("no active part; run nx_create_part first");

            Body body = ResolveBody(parts[1].Trim());
            Edge[] edges = body.GetEdges();
            int i1 = int.Parse(parts[2], CultureInfo.InvariantCulture);
            int i2 = int.Parse(parts[3], CultureInfo.InvariantCulture);
            if (i1 < 0 || i1 >= edges.Length)
                return ErrJson("edge_index_1 out of range: " + i1 + " (have " + edges.Length + ")");
            if (i2 < 0 || i2 >= edges.Length)
                return ErrJson("edge_index_2 out of range: " + i2 + " (have " + edges.Length + ")");

            Edge e1 = edges[i1], e2 = edges[i2];
            string t1 = "", t2 = "";
            try { t1 = e1.SolidEdgeType.ToString(); } catch { }
            try { t2 = e2.SolidEdgeType.ToString(); } catch { }
            if (t1 != "Linear" || t2 != "Linear")
                return ErrJson("angle needs two straight edges; got " + t1 + " and " + t2
                    + " (pick line edges from nx_list_edges)");

            Point3d s1 = new Point3d(), en1 = new Point3d(), s2 = new Point3d(), en2 = new Point3d();
            e1.GetVertices(out s1, out en1);
            e2.GetVertices(out s2, out en2);
            double v1x = en1.X - s1.X, v1y = en1.Y - s1.Y, v1z = en1.Z - s1.Z;
            double v2x = en2.X - s2.X, v2y = en2.Y - s2.Y, v2z = en2.Z - s2.Z;
            double n1 = Math.Sqrt(v1x * v1x + v1y * v1y + v1z * v1z);
            double n2 = Math.Sqrt(v2x * v2x + v2y * v2y + v2z * v2z);
            if (n1 < 1e-9 || n2 < 1e-9) return ErrJson("degenerate (zero-length) edge");
            double dot = (v1x * v2x + v1y * v2y + v1z * v2z) / (n1 * n2);
            if (dot > 1.0) dot = 1.0; if (dot < -1.0) dot = -1.0;
            double ang = Math.Acos(dot) * 180.0 / Math.PI;          // [0,180]
            double acute = Math.Min(ang, 180.0 - ang);              // [0,90]

            string res = "angle=" + F(ang) + " deg (acute " + F(acute)
                + " deg) between edge " + i1 + " and edge " + i2;
            return "{\"ok\":true"
                + ",\"angle_deg\":" + F(ang)
                + ",\"acute_deg\":" + F(acute)
                + ",\"result\":\"" + Esc(res) + "\"}";
        }
        catch (Exception e)
        {
            return ErrJson("measure_angle failed: " + e.Message);
        }
    }

    // nx_create_centerline <view_id> <body_id> <face_index>
    // Symmetrical centreline (对称中心线) - the correct "shaft axis" annotation
    // for turned parts. AutomaticCenterlineBuilder was a dead end: Commit()
    // failed with NX status 1175325 even with the view added to its list (see
    // 受阻项调研档案). SymmetricalCenterlineBuilder with Type=FromFace
    // takes the cylindrical face of the shaft and draws its axis in the view.
    private static string CreateCenterline(string[] parts)
    {
        if (parts.Length < 4)
            return ErrJson("usage: nx_create_centerline <view_id> <body_id> <face_index>");
        try
        {
            _session = Session.GetSession();
            if (_part == null) return ErrJson("no active part; run nx_create_part first");
            try { _session.ApplicationSwitchImmediate("UG_APP_DRAFTING"); }
            catch (Exception ea) { Log("app switch warn: " + ea.Message); }

            DrawingSheet sheet;
            DraftingView view = ResolveViewAnySheet(parts[1].Trim(), out sheet);
            try { sheet.Open(); } catch { }

            Body body = ResolveBody(parts[2].Trim());
            Face[] faces = body.GetFaces();
            int fi = int.Parse(parts[3].Trim(), CultureInfo.InvariantCulture);
            if (fi < 0 || fi >= faces.Length)
                return ErrJson("face_index out of range: " + fi + " (have " + faces.Length + ")");
            Face face = faces[fi];

            int before = 0;
            try { before = _part.Annotations.Centerlines.ToArray().Length; } catch { }

            // centreline annotation is view-dependent: expand the target view first
            bool activated = false;
            try
            {
                if (!view.IsActiveForSketching) { view.ActivateForSketching(); activated = true; }
            }
            catch (Exception ea) { Log("activate warn: " + ea.Message); }

            SymmetricalCenterlineBuilder cb = null;
            try
            {
                cb = _part.Annotations.Centerlines.CreateSymmetricalCenterlineBuilder(null);
                cb.Type = SymmetricalCenterlineBuilder.Types.FromFace;
                try { cb.Settings.Extension = 3.0; }
                catch (Exception es) { Log("extension warn: " + es.Message); }

                // a pick point somewhere on the face (midpoint of its first edge)
                Point3d pick = new Point3d(0, 0, 0);
                try
                {
                    Edge[] fedges = face.GetEdges();
                    if (fedges.Length > 0)
                    {
                        Point3d s = new Point3d(), e2 = new Point3d();
                        fedges[0].GetVertices(out s, out e2);
                        pick = new Point3d((s.X + e2.X) / 2.0, (s.Y + e2.Y) / 2.0, (s.Z + e2.Z) / 2.0);
                    }
                }
                catch (Exception ep) { Log("pick point warn: " + ep.Message); }

                cb.Face.SetValue(face, view, pick);
                cb.Commit();
            }
            finally { try { if (cb != null) cb.Destroy(); } catch { } }

            // An expanded view changes how later drafting commands behave. The
            // NX12 .NET API has no DeactivateForSketching, so collapse it via an
            // application switch round trip and verify below.
            if (activated)
            {
                try
                {
                    _session.ApplicationSwitchImmediate("UG_APP_MODELING");
                    _session.ApplicationSwitchImmediate("UG_APP_DRAFTING");
                }
                catch (Exception ea) { Log("app switch back warn: " + ea.Message); }
            }

            try { _part.DrawingSheets.RefreshCurrentSheet(); } catch { }
            int after = 0;
            try { after = _part.Annotations.Centerlines.ToArray().Length; } catch { }
            if (after <= before)
                return ErrJson("symmetrical_centerline created nothing (centerlines "
                    + before + " -> " + after + "); check that the face is cylindrical "
                    + "and visible in the view");
            bool stillActive = false;
            try { stillActive = view.IsActiveForSketching; } catch { }

            return OkJson("centerlines", after.ToString(CultureInfo.InvariantCulture),
                "symmetrical centerline created in view '" + view.Name + "' (centerlines "
                + before + " -> " + after + (stillActive ? ", view left expanded" : "") + ")");
        }
        catch (Exception e)
        {
            return ErrJson("create_centerline failed: " + e.Message);
        }
    }

    // nx_create_roughness <pos_x> <pos_y> [lv=.. lb=.. le=.. [side=..]] [value] [text]
    // Surface finish (Ra) symbol - very common on machining drawings.
    // Entry: Part.Annotations.DraftingSurfaceFinishSymbols.CreateDraftingSurfaceFinishBuilder.
    private static string CreateRoughness(string[] parts)
    {
        if (parts.Length < 3)
            return ErrJson("usage: nx_create_roughness <pos_x> <pos_y> [lv=<view> lb=<body> le=<edge> [side=left|right]] [value] [text]");
        try
        {
            _session = Session.GetSession();
            if (_part == null) return ErrJson("no active part; run nx_create_part first");
            try { _session.ApplicationSwitchImmediate("UG_APP_DRAFTING"); }
            catch (Exception ea) { Log("app switch warn: " + ea.Message); }

            double posx = D(parts[1]);
            double posy = D(parts[2]);

            // Optional leader options first, then the positional value.
            LeaderOpts lo = new LeaderOpts();
            int vi = ParseLeaderOpts(parts, 3, lo);
            string value = (vi < parts.Length) ? parts[vi].Trim() : "1.6";

            NXOpen.Annotations.DraftingSurfaceFinishBuilder rb =
                _part.Annotations.DraftingSurfaceFinishSymbols.CreateDraftingSurfaceFinishBuilder(null);
            string jid = "";
            try
            {
                string lerr = AttachLeader(lo, rb.Leader);
                if (lerr != null) return ErrJson(lerr);
                rb.Origin.OriginPoint = new Point3d(posx, posy, 0.0);
                rb.Origin.Anchor = NXOpen.Annotations.OriginBuilder.AlignmentPosition.TopLeft;
                // A1 is the roughness value field (the "a1" slot of the symbol).
                rb.SingleRoughnessValue = true;
                rb.A1 = value;
                NXOpen.Annotations.DraftingSurfaceFinish sf =
                    (NXOpen.Annotations.DraftingSurfaceFinish)rb.Commit();
                try { sf.SetName("MCP_ROUGHNESS"); } catch { }
                try { jid = sf.JournalIdentifier; } catch { }
            }
            finally { try { rb.Destroy(); } catch { } }

            try { _part.DrawingSheets.RefreshCurrentSheet(); } catch { }
            return OkJson("roughness", jid, "created surface finish value=" + value);
        }
        catch (Exception e)
        {
            return ErrJson("create_roughness failed: " + e.Message);
        }
    }

    // nx_export_dwg <path.dwg|.dxf> [sheet_name]
    // DXF/DWG export. Entry is Session.DexManager.CreateDxfdwgCreator() - a NO-ARG
    // method, so its XML name has no "(" and is easy to miss when grepping for
    // signatures with parameters.
    private static string ExportDwg(string[] parts)
    {
        if (parts.Length < 2)
            return ErrJson("usage: nx_export_dwg <path.dwg|.dxf> [sheet_name]");
        try
        {
            _session = Session.GetSession();
            if (_part == null) return ErrJson("no active part; run nx_create_part first");

            string path = parts[1].Trim();
            string dir = null;
            try { dir = Path.GetDirectoryName(path); } catch { }
            if (!string.IsNullOrEmpty(dir)) { try { Directory.CreateDirectory(dir); } catch { } }

            // OutputTo must be set to Drafting, otherwise Commit() succeeds but
            // writes no file - same class of trap as SourceBuilder.SetSheets for PDF.
            try { _session.ApplicationSwitchImmediate("UG_APP_DRAFTING"); }
            catch (Exception ea) { Log("app switch warn: " + ea.Message); }

            NXOpen.DxfdwgCreator dx = _session.DexManager.CreateDxfdwgCreator();
            string defCopy = null, logFile = null;
            try
            {
                dx.OutputFile = path;
                dx.OutputTo = NXOpen.DxfdwgCreator.OutputToOption.Drafting;
                dx.OutputFileType = path.ToLowerInvariant().EndsWith(".dxf")
                    ? NXOpen.DxfdwgCreator.OutputFileTypeOption.Dxf
                    : NXOpen.DxfdwgCreator.OutputFileTypeOption.Dwg;
                // Try Explicit source part instead of DisplayPart: headless the
                // display-part route produced no file at all.
                dx.InputFile = _partPath ?? _part.FullPath;
                dx.ExportFrom = NXOpen.DxfdwgCreator.ExportFromOption.ExistingPart;
                dx.ExportAs = NXOpen.DxfdwgCreator.ExportAsOption.TwoD;
                try { dx.ExportData = NXOpen.DxfdwgCreator.ExportDataOption.Drawing; }
                catch (Exception ed) { Log("export data warn: " + ed.Message); }
                string sheetName = parts.Length > 2 ? parts[2].Trim() : "";
                if (!string.IsNullOrEmpty(sheetName))
                {
                    try { dx.DrawingList = sheetName; }
                    catch (Exception el) { Log("drawing list warn: " + el.Message); }
                }
                // The translator runs as a separate dxfdwg.exe process configured by
                // a .def settings file. Without SettingsFile the commit "succeeds"
                // and NOTHING happens - the same class of trap as the PDF export's
                // missing SourceBuilder.SetSheets(). We copy the NX default def,
                // turn its LOG_FILE on and pin UGI_DRAWING_NAMES to the requested
                // sheet so the translator has a real configuration and we get logs.
                string baseDir = Environment.GetEnvironmentVariable("UGII_BASE_DIR");
                if (string.IsNullOrEmpty(baseDir))
                    baseDir = @"C:\Program Files\Siemens\NX 12.0";
                string defSrc = Path.Combine(baseDir, "DXFDWG", "dxfdwg.def");
                if (File.Exists(defSrc))
                {
                    try
                    {
                        defCopy = Path.Combine(
                            string.IsNullOrEmpty(dir) ? Path.GetTempPath() : dir,
                            "dxfdwg_mcp.def");
                        logFile = Path.Combine(
                            string.IsNullOrEmpty(dir) ? Path.GetTempPath() : dir,
                            "dxfdwg_mcp.log");
                        try { if (File.Exists(defCopy)) File.Delete(defCopy); } catch { }
                        try { if (File.Exists(logFile)) File.Delete(logFile); } catch { }
                        string[] lines = File.ReadAllLines(defSrc);
                        var sb = new StringBuilder();
                        foreach (string ln in lines)
                        {
                            string outLn = ln;
                            if (ln.StartsWith("LOG_FILE", StringComparison.OrdinalIgnoreCase))
                                outLn = "LOG_FILE = " + logFile;
                            else if (ln.StartsWith("UGI_DRAWING_NAMES", StringComparison.OrdinalIgnoreCase)
                                     && !string.IsNullOrEmpty(sheetName))
                                outLn = "UGI_DRAWING_NAMES = " + sheetName;
                            sb.Append(outLn).Append("\r\n");
                        }
                        File.WriteAllText(defCopy, sb.ToString());
                        dx.SettingsFile = defCopy;
                    }
                    catch (Exception es) { Log("settings file warn: " + es.Message); }
                }
                else
                {
                    Log("dxfdwg.def not found at " + defSrc);
                }
                dx.Commit();
            }
            finally { try { dx.Destroy(); } catch { } }

            bool exists = File.Exists(path);
            long size = 0;
            if (exists) { try { size = new FileInfo(path).Length; } catch { } }
            if (exists)
                return OkJson("dwg", path, "exported " + size + " bytes");

            // no file: surface whatever the translator logged so the next
            // iteration does not have to guess
            string diag = "commit ok but file not found";
            if (!string.IsNullOrEmpty(logFile) && File.Exists(logFile))
            {
                string[] lg = File.ReadAllLines(logFile);
                var tail = new StringBuilder();
                int start = Math.Max(0, lg.Length - 12);
                for (int i = start; i < lg.Length; i++) tail.Append(lg[i]).Append(" | ");
                diag = diag + "; translator log tail: " + tail.ToString();
            }
            else
            {
                diag = diag + (defCopy != null
                    ? "; no translator log written (translator did not run?)"
                    : "; no dxfdwg.def found to configure the translator");
            }
            return OkJson("dwg", path, diag);
        }
        catch (Exception e)
        {
            return ErrJson("export_dwg failed: " + e.Message);
        }
    }

    /// compiled with the legacy csc, which predates C# 7 local functions.
    // nx_create_detail_view <parent_view_id> <x> <y> [radius] [scale] [view_name]
    // Detail (enlarged) view: circular boundary around a point in the parent view.
    // UF "smart point" from three scalar doubles - UFDraw.AddCircDetailView
    // rejects plain points ("点必须是一个智能点"); smart points are UF_SO objects.
    private static Tag CreateSmartPoint(NXOpen.UF.UFSession uf, double x, double y, double z)
    {
        Tag sx, sy, sz, pt;
        NXOpen.UF.UFSo.UpdateOption opt =
            NXOpen.UF.UFSo.UpdateOption.UpdateWithinModeling;
        uf.So.CreateScalarDouble(_part.Tag, opt, x, out sx);
        uf.So.CreateScalarDouble(_part.Tag, opt, y, out sy);
        uf.So.CreateScalarDouble(_part.Tag, opt, z, out sz);
        uf.So.CreatePoint3Scalars(_part.Tag, opt, new Tag[] { sx, sy, sz }, out pt);
        return pt;
    }

    // nx_create_detail_view <parent_view_id> <cx> <cy> <radius> <px> <py> [scale] [view_name]
    // Detail (enlarged) view. 2026-11-11 journal port (受阻项 §4 route A
    // completed): the GUI goes through NXOpen DetailViewBuilder and renders
    // fine (work/journal_capture/detail_view.cs). What the old 8-round attempt
    // was missing: Style.ViewStyleBase.PartName, plain boundary points in SHEET
    // coordinates, Origin.Placement.SetValue and builder.Associative=true right
    // before Commit. The UF routes (AddCircDetailView / AddDetailView) stay as
    // fallback - they create the view shell but the content never renders (§4).
    // Boundary semantics (both routes): centre + radius in SHEET coordinates.
    private static string CreateDetailView(string[] parts)
    {
        if (parts.Length < 7)
            return ErrJson("usage: nx_create_detail_view <parent_view_id> <cx> <cy> <radius> <px> <py> [scale] [view_name]");
        try
        {
            _session = Session.GetSession();
            if (_part == null) return ErrJson("no active part; run nx_create_part first");
            try { _session.ApplicationSwitchImmediate("UG_APP_DRAFTING"); }
            catch (Exception ea) { Log("app switch warn: " + ea.Message); }

            DrawingSheet sheet = CurrentSheet();
            DraftingView[] views = sheet.GetDraftingViews();
            if (views == null || views.Length == 0) return ErrJson("sheet has no drafting views");

            string token = parts[1].Trim();
            DraftingView parent = null;
            for (int i = 0; i < views.Length; i++)
            {
                string nm = ""; try { nm = views[i].Name; } catch { }
                string ji = ""; try { ji = views[i].JournalIdentifier; } catch { }
                if (token == i.ToString() || token == nm || token == ji) { parent = views[i]; break; }
            }
            if (parent == null) parent = views[0];

            double cx = D(parts[2]);
            double cy = D(parts[3]);
            double radius = D(parts[4]);
            if (radius <= 0.0) return ErrJson("radius must be > 0");
            double px = D(parts[5]);
            double py = D(parts[6]);
            double scale = 0.0;
            string name = (parts.Length > 8) ? parts[8].Trim() : "";
            // tolerate a name in the scale slot (scale omitted, name shifted left)
            if (parts.Length > 7 && !string.IsNullOrEmpty(parts[7].Trim()))
            {
                double s;
                if (double.TryParse(parts[7].Trim(), out s)) scale = s;
                else if (string.IsNullOrEmpty(name)) name = parts[7].Trim();
            }

            int before = 0;
            try { before = sheet.GetDraftingViews().Length; } catch { }

            string usedRoute = "";
            DraftingView created = null;

            // route 1: NXOpen DetailViewBuilder - the GUI-verified sequence (§4)
            try
            {
                NXOpen.Drawings.DetailViewBuilder dvb =
                    _part.DraftingViews.CreateDetailViewBuilder(null);
                try
                {
                    dvb.Type = NXOpen.Drawings.DetailViewBuilder.Types.Circular;
                    dvb.Parent.View.Value = parent;
                    try { dvb.Style.ViewStyleBase.PartName = _part.FullPath; } catch { }
                    try { dvb.Style.ViewStyleGeneral.ExtractedEdges =
                        NXOpen.Preferences.GeneralExtractedEdgesOption.Associative; } catch { }
                    // boundary points are SHEET coordinates (§4 route A experiment;
                    // the journal's final points are plain/RemoveParameters points)
                    dvb.BoundaryPoint1 = _part.Points.CreatePoint(new Point3d(cx, cy, 0.0));
                    dvb.BoundaryPoint2 = _part.Points.CreatePoint(new Point3d(cx + radius, cy, 0.0));
                    if (scale > 0.0)
                    {
                        dvb.Scale.Numerator = scale;
                        dvb.Scale.Denominator = 1.0;
                    }
                    dvb.Origin.Placement.SetValue(null, _part.Views.WorkView,
                        new Point3d(px, py, 0.0));
                    dvb.Associative = true;
                    NXOpen.NXObject dobj = dvb.Commit();
                    created = dobj as DraftingView;
                    usedRoute = "builder";
                }
                finally { try { dvb.Destroy(); } catch { } }
            }
            catch (Exception xb)
            {
                Log("detail builder route failed (" + xb.Message + "); UF fallback");
                created = null;
            }

            // route 2: UF fallback - shell only, content may not render (§4)
            if (created == null)
            {
                NXOpen.UF.UFSession uf = NXOpen.UF.UFSession.GetUFSession();
                Tag dvTag = Tag.Null;
                // Optional model-space height (parts[9]) for the circular-boundary
                // smart points: the points must be VISIBLE in the parent member view
                // (unobstructed), e.g. z = top face height or hovering above the
                // solid for a top view. 0 (inside the block) fails with
                // "点在成员视图中不可见".
                double detZ = (parts.Length > 9 && !string.IsNullOrEmpty(parts[9].Trim()))
                    ? D(parts[9]) : 0.0;
                try
                {
                    // circular route first: smart points + true circular boundary
                    Tag cP = CreateSmartPoint(uf, cx, cy, detZ);
                    Tag rP = CreateSmartPoint(uf, cx + radius, cy, detZ);
                    if (cP == Tag.Null || rP == Tag.Null)
                        throw new Exception("smart point creation failed");
                    // dwg_reference_point behaves like METRES while the xy boundary
                    // behaves like millimetres (empirically: refPt in mm places the
                    // detail view ~1000x off-sheet and the PDF shows only the parent
                    // boundary box; refPt/1000 puts it where asked).
                    double[] refPtC = new double[] { px / 1000.0, py / 1000.0 };
                    uf.Draw.AddCircDetailView(sheet.Tag, parent.Tag, cP, rP,
                        scale > 0.0 ? scale : 1.0, refPtC, out dvTag);
                    usedRoute = "circular";
                }
                catch (Exception ec)
                {
                    Log("circ detail route failed (" + ec.Message + "); trying rectangle");
                    // rectangular fallback: plain 2D doubles in drawing coordinates
                    // (uf_draw.h: "Left lower / right upper corner of area to create
                    // detailed view, in drawing coordinates")
                    dvTag = Tag.Null;
                    try
                    {
                        double[] xy1 = new double[] { cx - radius, cy - radius };
                        double[] xy2 = new double[] { cx + radius, cy + radius };
                        double[] refPt = new double[] { px / 1000.0, py / 1000.0 };
                        uf.Draw.AddDetailView(sheet.Tag, parent.Tag, xy1, xy2,
                            scale > 0.0 ? scale : 1.0, refPt, out dvTag);
                        usedRoute = "rectangle";
                    }
                    catch (Exception eu)
                    {
                        return ErrJson("AddDetailView failed: " + eu.Message);
                    }
                }
                if (dvTag == Tag.Null)
                    return ErrJson("detail view returned a null view tag");

                try
                {
                    created = NXOpen.Utilities.NXObjectManager.Get(dvTag) as DraftingView;
                }
                catch { }
                if (created == null)
                {
                    DraftingView[] after = sheet.GetDraftingViews();
                    if (after.Length > before) created = after[after.Length - 1];
                }
                if (created == null)
                    return ErrJson("detail view tag could not be resolved to a view");
            }

            if (!string.IsNullOrEmpty(name))
            {
                try { created.SetName(name); } catch { }
            }
            try { ForceUpdateSheet(sheet); } catch { }

            string id = ""; try { id = created.JournalIdentifier; } catch { }
            int count = 0;
            try { count = sheet.GetDraftingViews().Length; } catch { }
            return OkJson("view", id, "detail view created via " + usedRoute
                + " route, views=" + count
                + " boundary=center(" + F(cx) + "," + F(cy) + ") r=" + F(radius)
                + " placed=(" + F(px) + "," + F(py) + ")"
                + (scale > 0.0 ? " scale=" + F(scale) + ":1" : ""));
        }
        catch (Exception e)
        {
            return ErrJson("create_detail_view failed: " + e.Message);
        }
    }

    // nx_create_title_block <pos_x> <pos_y>
    // Places a title block on the current sheet.
    private static string CreateTitleBlock(string[] parts)
    {
        if (parts.Length < 3)
            return ErrJson("usage: nx_create_title_block <pos_x> <pos_y>");
        try
        {
            _session = Session.GetSession();
            if (_part == null) return ErrJson("no active part; run nx_create_part first");
            try { _session.ApplicationSwitchImmediate("UG_APP_DRAFTING"); }
            catch (Exception ea) { Log("app switch warn: " + ea.Message); }

            double x = D(parts[1]);
            double y = D(parts[2]);

            int before = 0;
            try { before = _part.DraftingManager.TitleBlocks.ToArray().Length; } catch { }

            NXOpen.Annotations.DefineTitleBlockBuilder tbb =
                _part.DraftingManager.TitleBlocks.CreateDefineTitleBlockBuilder(null);
            try
            {
                // Origin here is a plain Point3d, not an OriginBuilder.
                tbb.Origin = new Point3d(x, y, 0.0);
                tbb.Commit();
            }
            finally { try { tbb.Destroy(); } catch { } }

            int after = 0;
            try { after = _part.DraftingManager.TitleBlocks.ToArray().Length; } catch { }

            try { ForceUpdateSheet(CurrentSheet()); } catch { }
            return OkJson("title_block", "ok",
                "title block created at " + F(x) + "," + F(y)
                + "  count " + before + " -> " + after
                + (after <= before ? "  [WARNING: nothing was actually created]" : ""));
        }
        catch (Exception e)
        {
            return ErrJson("create_title_block failed: " + e.Message);
        }
    }

    // nx_set_attribute <name> <value...> [dim=<addr>|face=<addr>]
    // Title-block cells normally display PART ATTRIBUTES, so filling a title block
    // means setting attributes. Value may contain spaces (tokens are re-joined).
    // dim=<addr> (shift 31, 2026-11-15): stamp the attribute on DRAWING
    // DIMENSIONS instead of the part - the operation tag the process engineer
    // puts on key dimensions (nx_set_attribute OP 10 dim=dim:0,2-3) and
    // nx_export_dimension_csv group_by=op groups the inspection sheet by.
    // The address follows the shift-30 batch convention (dim:<row> /
    // dim:<a>-<b> inclusive range / dimension name, comma-separated) and must
    // be the LAST argument, so multi-word part-level values keep their old
    // behaviour. All-or-nothing: every address resolves before anything is
    // applied, one undo mark covers the batch, and a read-back compare per
    // dimension rolls everything back on a silent miss.
    // face=<addr> (shift 33, 2026-11-17): same stamping on MODEL FACES -
    // the OP tag the hole-table export groups by (nx_export_hole_table_csv
    // group_by=op, faces carry the hole walls' face_index) plus the
    // 夹持面/加工面 labeling next to nx_set_color. Address BODY_n:f<i>
    // (0-based nx_list_faces order, comma-separated batch, same
    // all-or-nothing + undo + read-back discipline).
    private static string SetAttributeCmd(string[] parts)
    {
        if (parts.Length < 3)
            return ErrJson("usage: nx_set_attribute <name> <value...> [dim=<addr>|face=<addr>]  (the target token must be LAST; dim addr = dim:<row> from nx_list_dimensions (0-based) | dim:<a>-<b> inclusive range | dimension name; face addr = BODY_n:f<i> from nx_list_faces, comma-separated for a batch - all-or-nothing)");
        try
        {
            _session = Session.GetSession();
            if (_part == null) return ErrJson("no active part; run nx_create_part first");

            string name = parts[1].Trim();
            // The batch target is only recognized as the LAST token: a value
            // like "length dim=5" would otherwise be silently split.
            string dimToken = "";
            string faceToken = "";
            int valueEnd = parts.Length;
            string last = parts[parts.Length - 1];
            if (last.StartsWith("dim=", StringComparison.OrdinalIgnoreCase)
                && last.Length > 4)
            {
                dimToken = last.Substring(4).Trim();
                valueEnd = parts.Length - 1;
            }
            else if (last.StartsWith("face=", StringComparison.OrdinalIgnoreCase)
                && last.Length > 5)
            {
                faceToken = last.Substring(5).Trim();
                valueEnd = parts.Length - 1;
            }
            if (valueEnd < 3)
                return ErrJson("no value: nx_set_attribute <name> <value...> [dim=<addr>|face=<addr>] (the attribute value is missing)");
            var sb = new StringBuilder();
            for (int i = 2; i < valueEnd; i++)
            {
                if (i > 2) sb.Append(" ");
                sb.Append(parts[i]);
            }
            string value = sb.ToString().Trim();

            if (dimToken.Length == 0 && faceToken.Length == 0)
            {
                // Second arg is the array INDEX, not the type: -1 means "not an array".
                _part.SetUserAttribute(name, -1, value, NXOpen.Update.Option.Now);
                return OkJson("attribute", name, "set " + name + " = " + value);
            }

            if (faceToken.Length > 0)
            {
                // Face route (shift 33): stamp the attribute on model FACES -
                // the OP tag nx_export_hole_table_csv group_by=op sorts the
                // drill sheet by, and the 夹持面/加工面 labeling next to
                // nx_set_color. Same all-or-nothing discipline as the
                // dimension route: resolve the whole batch first (one bad
                // address refuses everything), one undo mark, per-face
                // read-back rolls the batch back on a silent miss.
                var faceTargets = new List<NXOpen.Face>();
                var faceAddrs = new List<string>();
                try
                {
                    foreach (string a in faceToken.Split(','))
                    {
                        string addr = a.Trim();
                        if (addr.Length == 0)
                            throw new Exception("empty face address in '" + faceToken + "'");
                        faceTargets.Add(ResolveFaceForAttr(addr));
                        faceAddrs.Add(addr);
                    }
                }
                catch (Exception er)
                {
                    return ErrJson("batch resolve failed: " + er.Message);
                }
                if (faceTargets.Count == 0)
                    return ErrJson("batch resolve failed: no face address in '" + faceToken + "'");

                NXOpen.Session.UndoMarkId fmark =
                    _session.SetUndoMark(NXOpen.Session.MarkVisibility.Visible,
                                         "Set Face Attribute");

                var fecho = new System.Text.StringBuilder();
                bool ffailed = false;
                string ffailWhy = "";
                for (int i = 0; i < faceTargets.Count; i++)
                {
                    NXOpen.Face ft = faceTargets[i];
                    try
                    {
                        ft.SetUserAttribute(name, -1, value, NXOpen.Update.Option.Now);
                    }
                    catch (Exception et)
                    {
                        ffailed = true;
                        ffailWhy = "set attribute failed on '" + faceAddrs[i] + "': " + et.Message;
                        break;
                    }
                    string got = "";
                    try { got = ft.GetStringUserAttribute(name, -1); } catch { }
                    if (got != value)
                    {
                        ffailed = true;
                        ffailWhy = "attribute read-back mismatch on '" + faceAddrs[i]
                                   + "': wanted '" + value + "' got '" + got + "'";
                        break;
                    }
                    if (fecho.Length > 0) fecho.Append("; ");
                    fecho.Append(faceAddrs[i] + ": " + name + "=" + value);
                }
                if (ffailed)
                {
                    try { _session.UndoToMark(fmark, null); } catch { }
                    return ErrJson(ffailWhy);
                }
                if (faceTargets.Count > 1)
                {
                    return OkJson("attribute", name,
                        "set " + name + " on " + faceTargets.Count + " face(s): "
                        + fecho.ToString() + " [addr=" + faceToken + "]");
                }
                return OkJson("attribute", name,
                    "set " + name + " = " + value + " on face " + faceAddrs[0]);
            }

            // Dimension route (shift 31): resolve the whole batch first, then
            // stamp + read back each target; any miss rolls the batch back so
            // the drawing is never half-tagged.
            string dimErr;
            List<DimTarget> targets = ResolveDimsForFit(dimToken, out dimErr);
            if (targets == null || targets.Count == 0) return ErrJson(dimErr);

            NXOpen.Session.UndoMarkId mark =
                _session.SetUndoMark(NXOpen.Session.MarkVisibility.Visible,
                                     "Set Dimension Attribute");

            var echo = new System.Text.StringBuilder();
            bool failed = false;
            string failWhy = "";
            for (int i = 0; i < targets.Count; i++)
            {
                NXOpen.Annotations.Dimension t = targets[i].Dim;
                try
                {
                    t.SetUserAttribute(name, -1, value, NXOpen.Update.Option.Now);
                }
                catch (Exception et)
                {
                    failed = true;
                    failWhy = "set attribute failed on '" + targets[i].Addr + "': " + et.Message;
                    break;
                }
                string got = "";
                try { got = t.GetStringUserAttribute(name, -1); } catch { }
                if (got != value)
                {
                    failed = true;
                    failWhy = "attribute read-back mismatch on '" + targets[i].Addr
                              + "': wanted '" + value + "' got '" + got + "'";
                    break;
                }
                if (echo.Length > 0) echo.Append("; ");
                echo.Append(targets[i].Addr + ": " + name + "=" + value);
            }
            if (failed)
            {
                try { _session.UndoToMark(mark, null); } catch { }
                return ErrJson(failWhy);
            }
            if (targets.Count > 1)
            {
                return OkJson("attribute", name,
                    "set " + name + " on " + targets.Count + " dimension(s): "
                    + echo.ToString() + " [addr=" + dimToken + "]");
            }
            return OkJson("attribute", name,
                "set " + name + " = " + value + " on dimension " + targets[0].Addr);
        }
        catch (Exception e)
        {
            return ErrJson("set_attribute failed: " + e.Message);
        }
    }

    // ResolveFaceForAttr: strict BODY_n:f<i> resolution for the face attribute
    // route (shift 33) - same address space as nx_list_faces / nx_measure
    // specs. Strict means no silent fallback: a stale/unknown id must fail
    // the batch (all-or-nothing) instead of stamping the wrong wall.
    private static NXOpen.Face ResolveFaceForAttr(string spec)
    {
        string s = spec.Trim();
        int ci = s.IndexOf(':');
        if (ci < 0)
            throw new Exception("bad face spec '" + s + "' (BODY_1:f<i>, 0-based nx_list_faces order)");
        Body body = ResolveBodyStrict(s.Substring(0, ci), "object");
        string kind = s.Substring(ci + 1).Trim();
        int idx;
        if (kind.Length < 2 || char.ToLowerInvariant(kind[0]) != 'f'
            || !int.TryParse(kind.Substring(1), out idx) || idx < 0)
            throw new Exception("bad face spec '" + s + "' (BODY_1:f<i>, 0-based nx_list_faces order)");
        Face[] faces = body.GetFaces();
        if (idx >= faces.Length)
            throw new Exception("face index out of range: " + idx + " ("
                + s.Substring(0, ci) + " has " + faces.Length + ")");
        return faces[idx];
    }

    // Resolve a component by instance name (first) or part file basename
    // (fallback, with or without .prt). Returns null + error message when no
    // or ambiguous match - ambiguity is refused even between instances of the
    // same prototype (refuse instead of guessing which instance moves).
    private static string ResolveComponent(string target,
        out NXOpen.Assemblies.Component resolved)
    {
        resolved = null;
        NXOpen.Assemblies.Component root = _part.ComponentAssembly.RootComponent;
        if (root == null) return "part has no components (not an assembly)";
        var all = new List<NXOpen.Assemblies.Component>();
        CollectComponents(root, all);
        var matches = new List<NXOpen.Assemblies.Component>();
        foreach (NXOpen.Assemblies.Component c in all)
        {
            string cn = "";
            try { cn = c.Name ?? ""; } catch { }
            if (cn == target) matches.Add(c);
        }
        if (matches.Count == 0)
        {
            string t2 = target.EndsWith(".prt", StringComparison.OrdinalIgnoreCase)
                ? target : target + ".prt";
            foreach (NXOpen.Assemblies.Component c in all)
            {
                string p = "";
                try { p = (c.Prototype as NXOpen.BasePart) != null
                    ? ((NXOpen.BasePart)c.Prototype).FullPath ?? "" : ""; } catch { }
                if (p.Length > 0 && p.EndsWith(t2, StringComparison.OrdinalIgnoreCase)
                    && (p.Length == t2.Length || p[p.Length - t2.Length - 1] == '\\'
                        || p[p.Length - t2.Length - 1] == '/'))
                    matches.Add(c);
            }
        }
        if (matches.Count == 0)
        {
            var known = new StringBuilder();
            foreach (NXOpen.Assemblies.Component c in all)
            {
                if (known.Length > 0) known.Append(", ");
                string cn = ""; try { cn = c.Name ?? c.DisplayName; } catch { }
                known.Append(cn);
            }
            return "unknown component " + target
                + (known.Length > 0 ? " (components: " + known.ToString() + ")"
                                    : " (assembly is empty)");
        }
        if (matches.Count > 1)
        {
            var names = new List<string>();
            foreach (NXOpen.Assemblies.Component c in matches)
            {
                try { names.Add((c.Prototype as NXOpen.BasePart) != null
                    ? ((NXOpen.BasePart)c.Prototype).FullPath : "?"); } catch { }
            }
            return "component id " + target + " matches " + matches.Count
                + " instances (" + string.Join("; ", names.ToArray())
                + ") - disambiguate by part file path";
        }
        resolved = matches[0];
        return null;
    }

    // nx_set_component_attribute <component> <name> <value...> [save=1]
    // Attribute writes land on the child PART (component.Prototype), NOT the
    // occurrence instance - nx_list_assembly / nx_export_bom_csv read attrs
    // from the prototype, so instance attributes would be invisible to the
    // BOM. The part must be loaded in session (Prototype resolves only when
    // loaded). save=1 additionally saves the child part (session edits do not
    // reach the .prt file otherwise - the wave-link save lesson).
    private static string SetComponentAttribute(string[] parts)
    {
        if (parts.Length < 4)
            return ErrJson("usage: nx_set_component_attribute <component> <name> <value...> [save=1]");
        try
        {
            _session = Session.GetSession();
            if (_part == null) return ErrJson("no active part; run nx_create_part first");

            // options may trail: strip a trailing save=N token
            bool save = false;
            int end = parts.Length;
            if (parts[end - 1].StartsWith("save=", StringComparison.OrdinalIgnoreCase))
            {
                save = parts[end - 1].Substring(5).Trim() == "1";
                end--;
            }
            string target = parts[1].Trim();
            string name = parts[2].Trim();
            var sb = new StringBuilder();
            for (int i = 3; i < end; i++)
            {
                if (i > 3) sb.Append(" ");
                sb.Append(parts[i]);
            }
            string value = sb.ToString().Trim();

            NXOpen.Assemblies.Component comp;
            string merr = ResolveComponent(target, out comp);
            if (merr != null) return ErrJson(merr);
            NXOpen.BasePart proto = comp.Prototype as NXOpen.BasePart;
            if (proto == null)
                return ErrJson("component " + target + " part is not loaded in session"
                    + " - attributes can only be written to loaded parts");

            proto.SetUserAttribute(name, -1, value, NXOpen.Update.Option.Now);
            // read-back self-verification
            string rb;
            try { rb = proto.GetStringUserAttribute(name, -1); }
            catch (Exception ge)
            {
                return ErrJson("attribute write not confirmed on " + target
                    + " (" + ge.Message + ")");
            }
            if (rb != value)
                return ErrJson("attribute read-back mismatch on " + target
                    + ": wrote " + value + ", read back " + rb);

            bool saved = false;
            if (save)
            {
                // enum members are literally named True/False (C# keywords,
                // hence the @-escape; no TrueValue alias on NX12)
                proto.Save(NXOpen.BasePart.SaveComponents.@True,
                           NXOpen.BasePart.CloseAfterSave.@False);
                saved = true;
            }
            return "{\"ok\":true,\"component\":\"" + Esc(target) + "\""
                + ",\"part\":\"" + Esc(proto.FullPath ?? "") + "\""
                + ",\"name\":\"" + Esc(name) + "\""
                + ",\"value\":\"" + Esc(value) + "\""
                + ",\"saved\":" + (saved ? "true" : "false")
                + ",\"message\":\"set " + name + " = " + value + " on " + target
                + (saved ? " (part saved)" : "") + "\""
                + "}";
        }
        catch (Exception e)
        {
            return ErrJson("set_component_attribute failed: " + e.Message);
        }
    }

    private static void CollectComponents(NXOpen.Assemblies.Component comp,
        List<NXOpen.Assemblies.Component> list)
    {
        NXOpen.Assemblies.Component[] children;
        try { children = comp.GetChildren(); }
        catch { return; }
        if (children == null) return;
        foreach (NXOpen.Assemblies.Component child in children)
        {
            list.Add(child);
            CollectComponents(child, list);
        }
    }

    // nx_move_component <component> <dx> <dy> <dz> [rot=xx,xy,xz,yx,yy,yz,zx,zy,zz] [save=1]
    // Reposition a component (fixture / sub-assembly placement, 工艺装配常用).
    // Route: ComponentAssembly.MoveComponent(Component, Vector3d, Matrix3x3)
    // (reflection-probed NX12 signature). Translation is the DISPLACEMENT
    // vector; read-back via Component.GetPosition(out origin, out orientation)
    // verifies the origin delta exactly. rot= is an incremental rotation as a
    // row-major orthonormal matrix (rounded input tolerated to 1e-4); the
    // resulting orientation is echoed so the empirical pre/post convention is
    // pinned by the live test. save=1 saves the (parent) work part.
    private static string MoveComponentCmd(string[] parts)
    {
        if (parts.Length < 5)
            return ErrJson("usage: nx_move_component <component> <dx> <dy> <dz>"
                + " [rot=xx,xy,xz,yx,yy,yz,zx,zy,zz] [save=1]");
        try
        {
            _session = Session.GetSession();
            if (_part == null) return ErrJson("no active part; run nx_create_part first");
            string target = parts[1].Trim();

            bool save = false;
            Matrix3x3 rot = new Matrix3x3();
            rot.Xx = 1.0; rot.Yy = 1.0; rot.Zz = 1.0;
            bool haveRot = false;
            double[] d = new double[3];
            int numsRead = 0;
            for (int i = 2; i < parts.Length; i++)
            {
                string p = parts[i];
                if (p.StartsWith("save=", StringComparison.OrdinalIgnoreCase))
                {
                    save = p.Substring(5).Trim() == "1";
                }
                else if (p.StartsWith("rot=", StringComparison.OrdinalIgnoreCase))
                {
                    string[] v = p.Substring(4).Split(',');
                    if (v.Length != 9)
                        return ErrJson("rot= needs 9 comma-joined values"
                            + " xx,xy,xz,yx,yy,yz,zx,zy,zz");
                    double[] ax = new double[3], ay = new double[3], az = new double[3];
                    double[] flat = new double[9];
                    for (int k = 0; k < 9; k++)
                    {
                        if (!double.TryParse(v[k], NumberStyles.Float,
                                CultureInfo.InvariantCulture, out flat[k]))
                            return ErrJson("rot value " + k + " is not a number: " + v[k]);
                        if (k < 3) ax[k] = flat[k];
                        else if (k < 6) ay[k - 3] = flat[k];
                        else az[k - 6] = flat[k];
                    }
                    // caller-supplied matrix: orthonormal right-handed to 1e-4
                    double la = Len3(ax), lb = Len3(ay), lc = Len3(az);
                    if (la < 1e-9 || lb < 1e-9 || lc < 1e-9)
                        return ErrJson("rot matrix has a degenerate axis");
                    for (int k = 0; k < 3; k++) { ax[k] /= la; ay[k] /= lb; az[k] /= lc; }
                    double dxy = Math.Abs(Dot3(ax, ay));
                    double dxz = Math.Abs(Dot3(ax, az));
                    double dyz = Math.Abs(Dot3(ay, az));
                    if (dxy > 1e-4 || dxz > 1e-4 || dyz > 1e-4)
                        return ErrJson("rot matrix axes are not orthogonal");
                    double det = Dot3(ax, Cross(ay, az));
                    if (Math.Abs(det - 1.0) > 1e-4)
                        return ErrJson("rot matrix must be right-handed (det="
                            + det.ToString("G6", CultureInfo.InvariantCulture) + ")");
                    rot = MatrixFromAxes(ax, ay, az);
                    haveRot = true;
                }
                else if (numsRead < 3)
                {
                    if (!double.TryParse(p, NumberStyles.Float,
                            CultureInfo.InvariantCulture, out d[numsRead]))
                        return ErrJson("translation value " + numsRead
                            + " is not a number: " + p);
                    numsRead++;
                }
                else
                {
                    return ErrJson("unknown option: " + p);
                }
            }
            if (numsRead < 3)
                return ErrJson("translation needs 3 numbers:"
                    + " nx_move_component <component> <dx> <dy> <dz>");

            NXOpen.Assemblies.Component comp;
            string merr = ResolveComponent(target, out comp);
            if (merr != null) return ErrJson(merr);

            Point3d oldO;
            Matrix3x3 oldM;
            comp.GetPosition(out oldO, out oldM);
            _part.ComponentAssembly.MoveComponent(
                comp, new Vector3d(d[0], d[1], d[2]), rot);
            Point3d newO;
            Matrix3x3 newM;
            comp.GetPosition(out newO, out newM);
            // read-back: origin must have moved by exactly the asked delta
            double oErr = Math.Sqrt(
                (newO.X - oldO.X - d[0]) * (newO.X - oldO.X - d[0])
                + (newO.Y - oldO.Y - d[1]) * (newO.Y - oldO.Y - d[1])
                + (newO.Z - oldO.Z - d[2]) * (newO.Z - oldO.Z - d[2]));
            if (oErr > 1e-6)
                return ErrJson("component did not move as asked (origin err "
                    + oErr.ToString("G3", CultureInfo.InvariantCulture) + ")");

            bool saved = false;
            if (save)
            {
                _part.Save(NXOpen.BasePart.SaveComponents.@True,
                           NXOpen.BasePart.CloseAfterSave.@False);
                saved = true;
            }
            return "{\"ok\":true,\"component\":\"" + Esc(target) + "\""
                + ",\"translation\":[" + V3(d[0]) + "," + V3(d[1]) + "," + V3(d[2]) + "]"
                + ",\"rotated\":" + (haveRot ? "true" : "false")
                + ",\"origin\":[" + V3(newO.X) + "," + V3(newO.Y) + "," + V3(newO.Z) + "]"
                + ",\"orientation\":[" + V3(newM.Xx) + "," + V3(newM.Xy) + "," + V3(newM.Xz)
                + "," + V3(newM.Yx) + "," + V3(newM.Yy) + "," + V3(newM.Yz)
                + "," + V3(newM.Zx) + "," + V3(newM.Zy) + "," + V3(newM.Zz) + "]"
                + ",\"saved\":" + (saved ? "true" : "false")
                + ",\"message\":\"moved " + Esc(target) + " by ("
                + V3(d[0]) + "," + V3(d[1]) + "," + V3(d[2]) + ")"
                + (haveRot ? " with rotation" : "")
                + " to origin=(" + V3(newO.X) + "," + V3(newO.Y) + "," + V3(newO.Z) + ")"
                + (saved ? " (assembly saved)" : "") + "\""
                + "}";
        }
        catch (Exception e)
        {
            return ErrJson("move_component failed: " + e.Message);
        }
    }

    // ---- drawing curves (图纸原生曲线) + annotation layout closed loop -------
    // 图纸曲线: UF_CURVE_create_line/arc while a drawing sheet is the active
    // display - the UF route creates the curve in the displayed space, i.e. on
    // the sheet (live-verified). UFCurve+Line/Arc structs have MarshalAs on
    // their Double[] fields (unlike SymbThreadData - probe evidence 2026-11-09).
    // 标注闭环: UF_DRF_ask_origin / ask_annotation_box (exact text bbox, sheet
    // coords) / ask_dimension_text read back; Annotation.AnnotationOrigin
    // setter moves a non-associative annotation. Together with
    // UF_DRAW_ask_view_borders + sheet Height/Length this feeds the
    // Python-side nx_check_drawing_layout overlap/out-of-sheet checker.

    private static double[] SheetIdentityMatrixTag(NXOpen.UF.UFSession uf, out Tag matrixTag)
    {
        // identity row-major matrix tag for sheet-space arcs (created per call,
        // cached by NX on the part - cheap enough for symbol drawing volumes)
        double[] m = new double[] { 1, 0, 0, 0, 1, 0, 0, 0, 1 };
        uf.Csys.CreateMatrix(m, out matrixTag);
        return m;
    }

    // nx_draw_line <x1> <y1> <x2> <y2>  (图纸坐标，落当前激活图纸)
    private static string DrawLine(string[] parts)
    {
        if (parts.Length < 5)
            return ErrJson("usage: nx_draw_line <x1> <y1> <x2> <y2>");
        try
        {
            _session = Session.GetSession();
            if (_part == null) return ErrJson("no active part");
            GetSheetToUse();  // must have an active sheet to draw on
            double[] xy = new double[4];
            for (int i = 0; i < 4; i++)
            {
                if (!double.TryParse(parts[1 + i], NumberStyles.Float,
                        CultureInfo.InvariantCulture, out xy[i]))
                    return ErrJson("coordinate " + i + " is not a number: " + parts[1 + i]);
            }
            NXOpen.UF.UFSession uf = NXOpen.UF.UFSession.GetUFSession();
            NXOpen.UF.UFCurve.Line ld = new NXOpen.UF.UFCurve.Line();
            ld.start_point = new double[] { xy[0], xy[1], 0.0 };
            ld.end_point = new double[] { xy[2], xy[3], 0.0 };
            Tag lineTag;
            uf.Curve.CreateLine(ref ld, out lineTag);
            if (lineTag == Tag.Null)
                return ErrJson("UF_CURVE_create_line returned a null tag");
            // read-back: the stored endpoints must match what was asked
            NXOpen.UF.UFCurve.Line rb = new NXOpen.UF.UFCurve.Line();
            uf.Curve.AskLineData(lineTag, out rb);
            double err = 0.0;
            if (rb.start_point == null || rb.end_point == null || rb.start_point.Length < 3)
                return ErrJson("line read-back returned no coordinates");
            err = Math.Max(err, Math.Abs(rb.start_point[0] - xy[0]) + Math.Abs(rb.start_point[1] - xy[1]));
            err = Math.Max(err, Math.Abs(rb.end_point[0] - xy[2]) + Math.Abs(rb.end_point[1] - xy[3]));
            if (err > 1e-6)
                return ErrJson("line did not land where asked (err "
                    + err.ToString("G3", CultureInfo.InvariantCulture) + ")");
            return "{\"ok\":true,\"tag\":" + lineTag
                + ",\"message\":\"sheet line ("
                + V3(xy[0]) + "," + V3(xy[1]) + ")->(" + V3(xy[2]) + "," + V3(xy[3]) + ")\""
                + "}";
        }
        catch (Exception e)
        {
            return ErrJson("draw_line failed: " + e.Message);
        }
    }

    // nx_draw_arc <cx> <cy> <radius> <start_deg> <end_deg>  (图纸坐标，逆时针角度)
    private static string DrawArc(string[] parts)
    {
        if (parts.Length < 6)
            return ErrJson("usage: nx_draw_arc <cx> <cy> <radius> <start_deg> <end_deg>");
        try
        {
            _session = Session.GetSession();
            if (_part == null) return ErrJson("no active part");
            GetSheetToUse();
            double[] v = new double[5];
            for (int i = 0; i < 5; i++)
            {
                if (!double.TryParse(parts[1 + i], NumberStyles.Float,
                        CultureInfo.InvariantCulture, out v[i]))
                    return ErrJson("value " + i + " is not a number: " + parts[1 + i]);
            }
            if (v[2] <= 0.0)
                return ErrJson("radius must be positive: " + parts[4]);
            NXOpen.UF.UFSession uf = NXOpen.UF.UFSession.GetUFSession();
            Tag matrixTag;
            SheetIdentityMatrixTag(uf, out matrixTag);
            NXOpen.UF.UFCurve.Arc ad = new NXOpen.UF.UFCurve.Arc();
            ad.matrix_tag = matrixTag;
            ad.start_angle = v[3] * Math.PI / 180.0;
            ad.end_angle = v[4] * Math.PI / 180.0;
            ad.arc_center = new double[] { v[0], v[1], 0.0 };
            ad.radius = v[2];
            Tag arcTag;
            uf.Curve.CreateArc(ref ad, out arcTag);
            if (arcTag == Tag.Null)
                return ErrJson("UF_CURVE_create_arc returned a null tag");
            // read-back: radius + centre must match (angles may come back as
            // equivalent geometry after NX normalization - compare loosely)
            NXOpen.UF.UFCurve.Arc rb = new NXOpen.UF.UFCurve.Arc();
            uf.Curve.AskArcData(arcTag, out rb);
            if (rb.arc_center == null || rb.arc_center.Length < 2)
                return ErrJson("arc read-back returned no centre");
            double cErr = Math.Abs(rb.arc_center[0] - v[0]) + Math.Abs(rb.arc_center[1] - v[1]);
            double rErr = Math.Abs(rb.radius - v[2]);
            if (cErr > 1e-6 || rErr > 1e-6)
                return ErrJson("arc did not land where asked (centre err "
                    + cErr.ToString("G3", CultureInfo.InvariantCulture) + ", radius err "
                    + rErr.ToString("G3", CultureInfo.InvariantCulture) + ")");
            return "{\"ok\":true,\"tag\":" + arcTag
                + ",\"message\":\"sheet arc c=(" + V3(v[0]) + "," + V3(v[1]) + ") r=" + V3(v[2])
                + " " + V3(v[3]) + ".." + V3(v[4]) + "deg\""
                + "}";
        }
        catch (Exception e)
        {
            return ErrJson("draw_arc failed: " + e.Message);
        }
    }

    // nx_delete_drawing_object <tag> - delete a line/arc/conic previously
    // drawn by nx_draw_line/nx_draw_arc (type-checked: only curve types
    // accepted, so a mistyped tag cannot kill a view or a model body).
    // 2026-11-11 live: UF_CURVE_create_line lands as type 2 (line), full
    // circles as type 3 (circle) and PARTIAL arcs as type 5 (spline - NX
    // stores them as NURBS), so the whitelist is 2/3/4/5.
    private static string DeleteDrawingObject(string[] parts)
    {
        if (parts.Length < 2)
            return ErrJson("usage: nx_delete_drawing_object <tag>");
        try
        {
            _session = Session.GetSession();
            if (_part == null) return ErrJson("no active part");
            int tagValue;
            if (!int.TryParse(parts[1].Trim(), out tagValue) || tagValue <= 0)
                return ErrJson("bad tag: " + parts[1]);
            Tag tag = (Tag)tagValue;
            NXOpen.UF.UFSession uf = NXOpen.UF.UFSession.GetUFSession();
            int objType, objSubtype;
            uf.Obj.AskTypeAndSubtype(tag, out objType, out objSubtype);
            // UF_line_type=2, UF_circle_type=3, UF_conic_type=4, UF_spline_type=5
            if (objType != 2 && objType != 3 && objType != 4 && objType != 5)
                return ErrJson("tag " + tagValue + " is a type-" + objType
                    + " object - only drawn lines/arcs (2/3/4/5) can be deleted here");
            uf.Obj.DeleteObject(tag);  // throws NXException on failure
            return OkJson("deleted", tagValue.ToString(), "deleted drawing curve tag " + tagValue);
        }
        catch (Exception e)
        {
            return ErrJson("delete_drawing_object failed: " + e.Message);
        }
    }

    // nx_read_annotations - enumerate every drafting annotation (type 25) and
    // dimension (type 26) in the part with sheet origin + exact text bounding
    // box (UF_DRF_ask_origin / ask_annotation_box). Text read back for
    // dimensions (GetDimensionText) and notes (SimpleDraftingAid.GetText);
    // other subtypes report "" text. Feeds nx_check_drawing_layout.
    // 2026-11-11 live: box (x,y) is the LOWER-LEFT corner of the text box in
    // sheet coords (note corner == note origin; dim box sits above the
    // dim-line anchor).
    private static string ReadAnnotations(string[] parts)
    {
        try
        {
            _session = Session.GetSession();
            if (_part == null) return ErrJson("no active part");
            NXOpen.UF.UFSession uf = NXOpen.UF.UFSession.GetUFSession();
            var items = new List<string>();
            for (int type = 25; type <= 26; type++)
            {
                Tag cur = Tag.Null;
                while (true)
                {
                    uf.Obj.CycleObjsInPart(_part.Tag, type, ref cur);
                    if (cur == Tag.Null) break;
                    int objType, objSubtype;
                    try { uf.Obj.AskTypeAndSubtype(cur, out objType, out objSubtype); }
                    catch { continue; }

                    double[] org = new double[3];
                    try { uf.Drf.AskOrigin(cur, org); } catch { org = null; }
                    double[] box = new double[3];
                    double blen = 0.0, bhei = 0.0;
                    bool haveBox = false;
                    try
                    {
                        uf.Drf.AskAnnotationTextBox(cur, box, out blen, out bhei);
                        haveBox = true;
                    }
                    catch { }

                    string text = "";
                    try
                    {
                        NXOpen.TaggedObject obj = NXOpen.Utilities.NXObjectManager.Get(cur);
                        NXOpen.Annotations.Dimension dim = obj as NXOpen.Annotations.Dimension;
                        if (dim != null)
                        {
                            string[] main, dual;
                            dim.GetDimensionText(out main, out dual);
                            text = string.Join(" | ", main ?? new string[0]);
                        }
                        else
                        {
                            NXOpen.Annotations.SimpleDraftingAid sda =
                                obj as NXOpen.Annotations.SimpleDraftingAid;
                            if (sda != null)
                            {
                                string[] lines = sda.GetText();
                                text = string.Join(" | ", lines ?? new string[0]);
                            }
                        }
                    }
                    catch { }

                    string typeName = objType == 25 ? "annotation" : "dimension";
                    var sb = new StringBuilder();
                    sb.Append("{\"tag\":").Append(cur);
                    sb.Append(",\"type\":\"").Append(typeName).Append("\"");
                    sb.Append(",\"subtype\":").Append(objSubtype);
                    sb.Append(",\"text\":\"").Append(Esc(text)).Append("\"");
                    if (org != null && org.Length >= 2)
                        sb.Append(",\"origin\":[").Append(V3(org[0])).Append(",").Append(V3(org[1])).Append("]");
                    else
                        sb.Append(",\"origin\":[]");
                    if (haveBox && box != null && box.Length >= 2)
                        sb.Append(",\"box\":{\"x\":").Append(V3(box[0]))
                          .Append(",\"y\":").Append(V3(box[1]))
                          .Append(",\"w\":").Append(V3(blen))
                          .Append(",\"h\":").Append(V3(bhei)).Append("}");
                    else
                        sb.Append(",\"box\":null");
                    sb.Append("}");  // close the annotation object (2026-11-11 live: missing brace made the whole reply unparseable)
                    items.Add(sb.ToString());
                }
            }
            var all = new StringBuilder();
            all.Append("{\"ok\":true,\"annotations\":[");
            for (int i = 0; i < items.Count; i++)
            {
                if (i > 0) all.Append(",");
                all.Append(items[i]);
            }
            all.Append("],\"count\":").Append(items.Count);
            all.Append(",\"result\":\"").Append(Esc("found " + items.Count + " annotation(s) on sheet")).Append("\"}");
            return all.ToString();
        }
        catch (Exception e)
        {
            return ErrJson("read_annotations failed: " + e.Message);
        }
    }

    // nx_read_view_borders - sheet size + per-view border rectangle (sheet
    // coords) for the active sheet; feeds nx_check_drawing_layout.
    // 2026-11-11 live: borders come back as [xmin, ymin, xmax, ymax] (the
    // base view's centre lands exactly on its CreateBaseView point).
    private static string ReadViewBorders(string[] parts)
    {
        try
        {
            _session = Session.GetSession();
            if (_part == null) return ErrJson("no active part");
            DrawingSheet sheet = GetSheetToUse();
            NXOpen.UF.UFSession uf = NXOpen.UF.UFSession.GetUFSession();
            var views = new List<string>();
            foreach (DraftingView v in sheet.GetDraftingViews())
            {
                string nm = ""; try { nm = v.Name; } catch { }
                string ji = ""; try { ji = v.JournalIdentifier; } catch { }
                double[] borders = new double[4];
                try { uf.Draw.AskViewBorders(v.Tag, borders); } catch { borders = null; }
                var sb = new StringBuilder();
                sb.Append("{\"journal_id\":\"").Append(Esc(ji)).Append("\"");
                sb.Append(",\"name\":\"").Append(Esc(nm)).Append("\"");
                if (borders != null && borders.Length >= 4)
                    sb.Append(",\"borders\":[").Append(V3(borders[0])).Append(",")
                      .Append(V3(borders[1])).Append(",").Append(V3(borders[2])).Append(",")
                      .Append(V3(borders[3])).Append("]");
                else
                    sb.Append(",\"borders\":[]");
                sb.Append("}");
                views.Add(sb.ToString());
            }
            double h = 0.0, len = 0.0;
            try { h = sheet.Height; len = sheet.Length; } catch { }
            var all = new StringBuilder();
            all.Append("{\"ok\":true,\"sheet_length\":").Append(V3(len));
            all.Append(",\"sheet_height\":").Append(V3(h));
            all.Append(",\"views\":[");
            for (int i = 0; i < views.Count; i++)
            {
                if (i > 0) all.Append(",");
                all.Append(views[i]);
            }
            all.Append("],\"count\":").Append(views.Count);
            all.Append(",\"result\":\"").Append(Esc("sheet " + sheet.Name + " " + views.Count + " view(s)")).Append("\"}");
            return all.ToString();
        }
        catch (Exception e)
        {
            return ErrJson("read_view_borders failed: " + e.Message);
        }
    }

    // nx_move_view <view_id> <x> <y> - move a drawing view so its border
    // CENTRE lands at the given sheet point (same convention as view
    // placement: nx_read_view_borders centre == the placement point, live
    // 2026-11-11). Implementation (2026-11-14 shift 25): read the border
    // centre, translate the view's DrawingReferencePoint by the delta via
    // UF_DRAW_move_view, then read the border back and demand the centre
    // hit the request (explicit error otherwise). Closes the drawing
    // layout loop: nx_read_view_borders -> (overlap) -> nx_move_view for
    // VIEWS, nx_move_annotation for annotations. Related views (projections
    // anchored to a parent) may drag along or refuse - the read-back is the
    // arbiter either way.
    private static string MoveDrawingView(string[] parts)
    {
        if (parts.Length < 4)
            return ErrJson("usage: nx_move_view <view_id> <x> <y>");
        try
        {
            _session = Session.GetSession();
            if (_part == null) return ErrJson("no active part");
            DrawingSheet sheet;
            // STRICT resolver: name/jid/0-based index from
            // nx_list_drafting_views - a wrong view id must error, not
            // silently move the first view on the sheet.
            DraftingView view = ResolveViewStrict(parts[1].Trim(), out sheet);
            double tx, ty;
            if (!double.TryParse(parts[2], NumberStyles.Float,
                    CultureInfo.InvariantCulture, out tx))
                return ErrJson("x is not a number: " + parts[2]);
            if (!double.TryParse(parts[3], NumberStyles.Float,
                    CultureInfo.InvariantCulture, out ty))
                return ErrJson("y is not a number: " + parts[3]);
            NXOpen.UF.UFSession uf = NXOpen.UF.UFSession.GetUFSession();
            double[] b0 = new double[4];
            try { uf.Draw.AskViewBorders(view.Tag, b0); }
            catch (Exception eb) { return ErrJson("view border lookup failed: " + eb.Message); }
            double cx0 = (b0[0] + b0[2]) / 2.0, cy0 = (b0[1] + b0[3]) / 2.0;
            double dx = tx - cx0, dy = ty - cy0;
            if (Math.Abs(dx) < 0.005 && Math.Abs(dy) < 0.005)
                return "{\"ok\":true,\"moved\":false,\"before\":[" + V3(cx0) + ","
                    + V3(cy0) + "],\"after\":[" + V3(cx0) + "," + V3(cy0)
                    + "],\"result\":\"" + Esc("view already at ("
                    + V3(tx) + "," + V3(ty) + ")") + "\"}";
            Point3d rp = view.GetDrawingReferencePoint();
            double[] newRef = new double[] { rp.X + dx, rp.Y + dy };
            uf.Draw.MoveView(view.Tag, newRef);
            double[] b1 = new double[4];
            try { uf.Draw.AskViewBorders(view.Tag, b1); }
            catch (Exception eb) { return ErrJson("post-move border lookup failed: " + eb.Message); }
            double cx1 = (b1[0] + b1[2]) / 2.0, cy1 = (b1[1] + b1[3]) / 2.0;
            double err = Math.Abs(cx1 - tx) + Math.Abs(cy1 - ty);
            if (err > 0.01)
                return ErrJson("view did not land where asked (centre err "
                    + err.ToString("G3", CultureInfo.InvariantCulture)
                    + " - target (" + V3(tx) + "," + V3(ty) + "), landed ("
                    + V3(cx1) + "," + V3(cy1) + "))");
            try { _part.DrawingSheets.RefreshCurrentSheet(); } catch { }
            return "{\"ok\":true,\"moved\":true,\"before\":[" + V3(cx0) + ","
                + V3(cy0) + "],\"after\":[" + V3(cx1) + "," + V3(cy1)
                + "],\"border_after\":[" + V3(b1[0]) + "," + V3(b1[1]) + ","
                + V3(b1[2]) + "," + V3(b1[3])
                + "],\"result\":\"" + Esc("view moved to (" + V3(tx) + ","
                + V3(ty) + ")") + "\"}";
        }
        catch (Exception e)
        {
            return ErrJson("move_view failed: " + e.Message);
        }
    }

    // nx_move_annotation <tag> <x> <y> - move an annotation origin to a new
    // sheet position (Annotation.AnnotationOrigin setter). Refused only for
    // genuinely associative origins (HasAssociativeOrigin) - 2026-11-11
    // live: dimension text moves fine (dim line + arrows stay attached to
    // the view, NX does not snap it back), so the closing loop can fix
    // overlapping dim text too. Read-back verified.
    private static string MoveAnnotation(string[] parts)
    {
        if (parts.Length < 4)
            return ErrJson("usage: nx_move_annotation <tag> <x> <y>");
        try
        {
            _session = Session.GetSession();
            if (_part == null) return ErrJson("no active part");
            int tagValue;
            if (!int.TryParse(parts[1].Trim(), out tagValue) || tagValue <= 0)
                return ErrJson("bad tag: " + parts[1]);
            double nx = 0.0, ny = 0.0;
            if (!double.TryParse(parts[2], NumberStyles.Float, CultureInfo.InvariantCulture, out nx)
                || !double.TryParse(parts[3], NumberStyles.Float, CultureInfo.InvariantCulture, out ny))
                return ErrJson("origin needs 2 numbers: nx_move_annotation <tag> <x> <y>");
            NXOpen.TaggedObject obj = NXOpen.Utilities.NXObjectManager.Get((Tag)tagValue);
            NXOpen.Annotations.Annotation ann = obj as NXOpen.Annotations.Annotation;
            if (ann == null)
                return ErrJson("tag " + tagValue + " is not an annotation");
            bool assoc = false;
            try { assoc = ann.HasAssociativeOrigin; } catch { }
            if (assoc)
                return ErrJson("annotation tag " + tagValue
                    + " has an associative origin - NX snaps it back; delete and re-create instead");
            Point3d oldO = ann.AnnotationOrigin;
            ann.AnnotationOrigin = new Point3d(nx, ny, 0.0);
            Point3d newO = ann.AnnotationOrigin;
            double err = Math.Abs(newO.X - nx) + Math.Abs(newO.Y - ny);
            if (err > 1e-6)
                return ErrJson("annotation did not move as asked (err "
                    + err.ToString("G3", CultureInfo.InvariantCulture) + ")");
            return "{\"ok\":true,\"tag\":" + tagValue
                + ",\"before\":[" + V3(oldO.X) + "," + V3(oldO.Y) + "]"
                + ",\"origin\":[" + V3(newO.X) + "," + V3(newO.Y) + "]"
                + ",\"message\":\"annotation " + tagValue + " moved to ("
                + V3(newO.X) + "," + V3(newO.Y) + ")\""
                + "}";
        }
        catch (Exception e)
        {
            return ErrJson("move_annotation failed: " + e.Message);
        }
    }

    // nx_list_attributes
    // Read back the part attributes (what a title block would display).
    private static string ListAttributes(string[] parts)
    {
        try
        {
            _session = Session.GetSession();
            if (_part == null) return ErrJson("no active part; run nx_create_part first");

            var items = new System.Collections.Generic.List<string>();
            var attrs = new StringBuilder();
            attrs.Append("{");
            bool first = true;
            NXOpen.NXObject.AttributeInformation[] atts = _part.GetUserAttributes();
            if (atts != null)
            {
                foreach (NXOpen.NXObject.AttributeInformation a in atts)
                {
                    string t = ""; try { t = a.Title; } catch { }
                    string v = "";
                    try { v = a.StringValue; } catch { }
                    if (string.IsNullOrEmpty(v)) { try { v = a.IntegerValue.ToString(CultureInfo.InvariantCulture); } catch { } }
                    if (string.IsNullOrEmpty(v)) { try { v = a.RealValue.ToString(CultureInfo.InvariantCulture); } catch { } }
                    items.Add(t + "=" + v);
                    // structured map alongside the human-readable result string
                    // (process-card export parses this, not the message text)
                    if (!first) attrs.Append(",");
                    first = false;
                    attrs.Append("\"").Append(Esc(t)).Append("\":\"").Append(Esc(v)).Append("\"");
                }
            }
            attrs.Append("}");
            return "{\"ok\":true,\"attributes\":\""
                + items.Count.ToString(CultureInfo.InvariantCulture)
                + "\",\"attrs\":" + attrs.ToString()
                + ",\"result\":\"" + Esc("found " + items.Count + " attribute(s) ["
                + string.Join(", ", items.ToArray()) + "]") + "\"}";
        }
        catch (Exception e)
        {
            return ErrJson("list_attributes failed: " + e.Message);
        }
    }

    // nx_create_sheet_border [zones=1]
    // Sheet border lines + optional zone letters/numbers.
    // [NX12 port] Drawings.BordersAndZonesBuilder is deprecated in NX10.0.0; the
    // supported route is Diagramming.SheetBordersAndZonesBuilder, reached via
    // Part.DiagrammingManager.SheetBordersAndZones.
    private static string CreateSheetBorder(string[] parts)
    {
        try
        {
            _session = Session.GetSession();
            if (_part == null) return ErrJson("no active part; run nx_create_part first");
            try { _session.ApplicationSwitchImmediate("UG_APP_DRAFTING"); }
            catch (Exception ea) { Log("app switch warn: " + ea.Message); }

            bool zones = !(parts.Length > 1 && parts[1].Trim() == "0");

            int before = 0;
            try { before = _part.DiagrammingManager.SheetBordersAndZones.ToArray().Length; } catch { }

            NXOpen.Diagramming.SheetBordersAndZonesBuilder bz =
                _part.DiagrammingManager.SheetBordersAndZones
                     .CreateSheetBordersAndZonesBuilder(null);
            try
            {
                bz.CreateBorders = true;
                // Zone sizes default to 0, which NX rejects:
                // "宽度必须大于零...或小于图纸页大小的四分之一".
                bz.HorizontalSize = 50.0;
                bz.VerticalSize = 50.0;
                bz.Width = 1.0;
                // Zone settings live on the sub-builder and CreateZones must be on.
                NXOpen.Diagramming.SheetZoneSettingsBuilder zs = bz.SheetZoneSettings;
                try { zs.CreateZones = true; }
                catch (Exception ez) { Log("zone create warn: " + ez.Message); }
                try { zs.HorizontalSize = 50.0; }
                catch (Exception ez) { Log("zone hsize warn: " + ez.Message); }
                try { zs.VerticalSize = 50.0; }
                catch (Exception ez) { Log("zone vsize warn: " + ez.Message); }
                try { zs.CreateZoneMarkings = true; }
                catch (Exception ez) { Log("zone marking warn: " + ez.Message); }
                if (zones)
                {
                    bz.CreateZoneLabels = true;
                    bz.CreateZoneMarking = true;
                }
                bz.Commit();
            }
            finally { try { bz.Destroy(); } catch { } }

            int after = 0;
            try { after = _part.DiagrammingManager.SheetBordersAndZones.ToArray().Length; } catch { }

            try { ForceUpdateSheet(CurrentSheet()); } catch { }
            return OkJson("border", "ok",
                "sheet border enabled zones=" + zones
                + "  count " + before + " -> " + after
                + (after <= before ? "  [WARNING: nothing was actually created]" : ""));
        }
        catch (Exception e)
        {
            return ErrJson("create_sheet_border failed: " + e.Message);
        }
    }

    private static bool AnnotationMatches(NXObject o, string token)
    {
        try { if (token == o.JournalIdentifier) return true; } catch { }
        try { if (token == o.Name) return true; } catch { }
        return false;
    }

    // nx_delete_annotation <id | kind:index>
    // Removes a note / dimension / GDT / roughness symbol. Needed because a stray
    // annotation cannot be removed any other way (nx_undo only reaches the most
    // recent visible mark, which is often not enough).
    // Deletion goes through Session.UpdateManager: AddToDeleteList + DoUpdate.
    private static string DeleteAnnotation(string[] parts)
    {
        if (parts.Length < 2)
            return ErrJson("usage: nx_delete_annotation <id|kind:index>  (kind = note|dim|gdt|rough)");
        try
        {
            _session = Session.GetSession();
            if (_part == null) return ErrJson("no active part; run nx_create_part first");
            string token = parts[1].Trim();

            // [NX12 port] Update.AddToDeleteList is deprecated exactly in NX12.0.0;
            // use Update.AddObjectsToDeleteList(TaggedObject[]) instead.
            var objs = new List<NXOpen.TaggedObject>();

            // ---- collect candidates by kind ----
            var notes = new List<NXOpen.Annotations.Note>();
            var dims = new List<NXOpen.Annotations.Dimension>();
            var gdts = new List<NXOpen.Annotations.Gdt>();
            var roughs = new List<NXOpen.Annotations.DraftingSurfaceFinish>();
            try { foreach (NXOpen.Annotations.Note n in _part.Notes.ToArray()) notes.Add(n); } catch { }
            try { foreach (NXOpen.Annotations.Dimension d in _part.Dimensions.ToArray()) dims.Add(d); } catch { }
            try { foreach (NXOpen.Annotations.Gdt g in _part.Gdts.ToArray()) gdts.Add(g); } catch { }
            try
            {
                foreach (NXOpen.Annotations.DraftingSurfaceFinish sf
                         in _part.Annotations.DraftingSurfaceFinishSymbols.ToArray()) roughs.Add(sf);
            }
            catch { }

            // ---- 1) exact id / name match across all kinds ----
            foreach (var n in notes) if (AnnotationMatches(n, token)) objs.Add(n);
            foreach (var d in dims) if (AnnotationMatches(d, token)) objs.Add(d);
            foreach (var g in gdts) if (AnnotationMatches(g, token)) objs.Add(g);
            foreach (var r in roughs) if (AnnotationMatches(r, token)) objs.Add(r);

            // ---- 2) fallback: "kind:index" ----
            if (objs.Count == 0 && token.Contains(":"))
            {
                string[] kv = token.Split(':');
                string kind = kv[0].Trim().ToLowerInvariant();
                int idx;
                if (kv.Length == 2 && int.TryParse(kv[1], NumberStyles.Integer, CultureInfo.InvariantCulture, out idx))
                {
                    if (kind == "note" && idx >= 0 && idx < notes.Count) objs.Add(notes[idx]);
                    else if (kind == "dim" && idx >= 0 && idx < dims.Count) objs.Add(dims[idx]);
                    else if (kind == "gdt" && idx >= 0 && idx < gdts.Count) objs.Add(gdts[idx]);
                    else if (kind == "rough" && idx >= 0 && idx < roughs.Count) objs.Add(roughs[idx]);
                    else return ErrJson("kind:index out of range: " + token);
                }
            }

            if (objs.Count == 0)
                return ErrJson("no annotation matched: " + token
                    + " (try nx_list_dimensions / nx_list_annotations first)");

            NXOpen.Session.UndoMarkId mark =
                _session.SetUndoMark(NXOpen.Session.MarkVisibility.Visible, "Delete Annotation");
            _session.UpdateManager.AddObjectsToDeleteList(objs.ToArray());
            _session.UpdateManager.DoUpdate(mark);

            return OkJson("deleted", token, "deleted " + objs.Count + " annotation(s)");
        }
        catch (Exception e)
        {
            return ErrJson("delete_annotation failed: " + e.Message);
        }
    }

    // nx_set_dimension_value <target_size> <new_value>
    // Find the associative dimension whose ComputedSize is closest to
    // <target_size>, then force its displayed value to <new_value> so the
    // drawing shows a mid-tolerance (中差) nominal. NX 12's Dimension API has
    // no public Value/BreakAssociativity, so we probe via reflection and apply
    // whatever override mechanism the loaded assembly exposes.
    private static string SetDimensionValue(string[] parts)
    {
        if (parts.Length < 3) return ErrJson("usage: nx_set_dimension_value <target_size> <new_value>");
        try
        {
            _session = Session.GetSession();
            if (_part == null) return ErrJson("no active part");
            double target = D(parts[1]);
            double nv = D(parts[2]);
            var dims = new List<NXOpen.Annotations.Dimension>();
            try { foreach (NXOpen.Annotations.Dimension d in _part.Dimensions.ToArray()) dims.Add(d); } catch { }
            if (dims.Count == 0) return ErrJson("no dimensions in part");

            NXOpen.Annotations.Dimension best = null;
            double bestErr = 1e9;
            foreach (var d in dims)
            {
                double cs = 0; try { cs = d.ComputedSize; } catch { continue; }
                double err = Math.Abs(cs - target);
                if (err < bestErr) { bestErr = err; best = d; }
            }
            if (best == null) return ErrJson("no dimension near " + F(target));

            var t = best.GetType();
            var sb = new System.Text.StringBuilder();
            // 1) try to detach associativity (any of these names)
            foreach (string mn in new[] { "BreakAssociativity", "Disassociate", "RemoveAllAssociativity", "MakeNonAssociative" })
            {
                var m = t.GetMethod(mn);
                if (m != null) { try { m.Invoke(best, null); sb.Append("broke(" + mn + ");"); } catch (Exception ex) { sb.Append("breakErr(" + mn + "):" + ex.Message + ";"); } break; }
            }
            // 2) try to set the displayed value
            bool setOk = false;
            var vp = t.GetProperty("Value");
            if (vp != null && vp.CanWrite) { try { vp.SetValue(best, nv, null); sb.Append("setValueProp;"); setOk = true; } catch (Exception ex) { sb.Append("setValuePropErr:" + ex.Message + ";"); } }
            if (!setOk)
            {
                var ms = t.GetMethod("SetValue", new System.Type[] { typeof(double) });
                if (ms != null) { try { ms.Invoke(best, new object[] { nv }); sb.Append("setValueMeth;"); setOk = true; } catch (Exception ex) { sb.Append("setValueMethErr:" + ex.Message + ";"); } }
            }
            if (!setOk)
            {
                // NX 12 Dimension has no public Value setter; the only supported
                // way to pin a displayed value is through the DimensionBuilder.
                // Open the builder on the dimension, set its Value, commit.
                try
                {
                    var mgrType = _part.Annotations.GetType();
                    var bld = mgrType.GetMethod("CreateDimensionBuilder");
                    if (bld != null)
                    {
                        object builder = bld.Invoke(_part.Annotations, new object[] { best });
                        var bt = builder.GetType();
                        bool bset = false;
                        var bvp = bt.GetProperty("Value");
                        if (bvp != null && bvp.CanWrite) { try { bvp.SetValue(builder, nv, null); bset = true; sb.Append("builderValue;"); } catch (Exception ex) { sb.Append("bValErr:" + ex.Message + ";"); } }
                        if (!bset)
                        {
                            var bvm = bt.GetMethod("SetValue", new System.Type[] { typeof(double) });
                            if (bvm != null) { try { bvm.Invoke(builder, new object[] { nv }); bset = true; sb.Append("builderSetValue;"); } catch (Exception ex) { sb.Append("bSetErr:" + ex.Message + ";"); } }
                        }
                        var commit = bt.GetMethod("Commit");
                        if (commit != null) { try { commit.Invoke(builder, null); setOk = true; } catch (Exception ex) { sb.Append("commitErr:" + ex.Message + ";"); } }
                        var destroy = bt.GetMethod("Destroy");
                        if (destroy != null) { try { destroy.Invoke(builder, null); } catch { } }
                    }
                    else sb.Append("noCreateDimBuilder;");
                }
                catch (Exception ex) { sb.Append("builderErr:" + ex.Message + ";"); }
            }
            if (!setOk)
            {
                // last resort: report candidate members to guide a follow-up fix
                sb.Append("NO_OVERRIDE; candidates: ");
                foreach (var p in t.GetProperties()) if (p.Name.ToLower().Contains("value") || p.Name.ToLower().Contains("assoc")) sb.Append(p.Name + "(" + (p.CanWrite ? "w" : "r") + ") ");
                foreach (var m in t.GetMethods()) if (m.Name.ToLower().Contains("value") || m.Name.ToLower().Contains("assoc") || m.Name.ToLower().Contains("break")) sb.Append(m.Name + "() ");
            }

            foreach (NXOpen.Drawings.DrawingSheet sh in _part.DrawingSheets.ToArray())
            {
                try { ForceUpdateSheet(sh); } catch { }
            }
            string jid = ""; try { jid = best.JournalIdentifier; } catch { }
            return OkJson("dimension", jid, "target=" + F(target) + " set=" + F(nv) + " " + sb.ToString());
        }
        catch (Exception e)
        {
            return ErrJson("set_dimension_value failed: " + e.Message);
        }
    }

    // nx_set_dimension_fit <dim_addr> <fit_code> [fitshow=symbols|symbols_tol|symbols_limits|tol_only]
    // nx_set_dimension_fit <dim_addr> clear [upper=..] [lower=..]   (shift 29:
    // revert the fit code to a plain bilateral two-line tolerance - the undo
    // path of the fit tools; default deviations = the values NX computed for
    // the fit, upper=/lower= override, decimals auto-sized so +0.021 survives)
    // Change an EXISTING dimension's limits-and-fits code (GB/T 1800) - the
    // process-engineer "swap the fit on the drawing" edit (shift 28, pairing
    // with shift 27's create-side fit=). Unlike nx_set_dimension_value this
    // never breaks associativity: the dimension stays tied to model geometry
    // and only the tolerance presentation moves.
    // Addressing (live probe 2026-11-14): NX12 dimension JournalIdentifiers
    // look like "ENTITY 26 1 1" - they CONTAIN SPACES, so they cannot cross
    // the space-tokenized pipe, AND they drift when further dimensions are
    // created (two creates echoed the same jid; the read-back showed two).
    // So the space-free addresses are:
    //   dim:<row>   0-based index into _part.Dimensions - THE SAME order
    //               nx_list_dimensions prints (same enumeration), i.e. the
    //               read-back row you picked IS the address; same fallback
    //               convention as nx_delete_annotation.
    //   <name>      the dimension Name (dim_name= at create time).
    //   <jid>       only when space-free (future-proof exact match).
    // The fit code is parsed and validated BEFORE any mutation (shift-27
    // trap 4: a rejected option must not leave a half-edited annotation).
    private static string SetDimensionFit(string[] parts)
    {
        if (parts.Length < 3)
            return ErrJson("usage: nx_set_dimension_fit <dim_addr> <fit_code> [fitshow=symbols|symbols_tol|symbols_limits|tol_only] | nx_set_dimension_fit <dim_addr> clear [upper=..] [lower=..]  (dim_addr = one address or a comma-separated batch: dim:<row> from nx_list_dimensions (0-based) | dim:<a>-<b> inclusive range | dimension name; batch is all-or-nothing - every address must resolve before anything is applied; clear reverts the limits-and-fits code to a plain bilateral two-line tolerance, keeping the deviations NX computed for the fit unless upper=/lower= override them)");
        try
        {
            _session = Session.GetSession();
            if (_part == null) return ErrJson("no active part");

            string token = parts[1].Trim();
            string codeTok = parts[2].Trim();
            // clear route (2026-11-15 shift 29): revert the fit code to a
            // plain bilateral two-line tolerance - the undo path of the
            // 27/28-shift fit= tools, e.g. when a drawing review rejects
            // the fit callout and the dimension must fall back to
            // deviations-only presentation.
            bool clear = codeTok.Equals("clear", StringComparison.OrdinalIgnoreCase)
                      || codeTok.Equals("fit=clear", StringComparison.OrdinalIgnoreCase);

            string showOpt = "";
            double upperOpt = 0.0, lowerOpt = 0.0;
            bool haveUpper = false, haveLower = false;
            for (int i = 3; i < parts.Length; i++)
            {
                string t = parts[i];
                if (t.StartsWith("fitshow=", StringComparison.OrdinalIgnoreCase)) showOpt = t.Substring(8).Trim();
                else if (t.StartsWith("upper=", StringComparison.OrdinalIgnoreCase))
                {
                    if (!double.TryParse(t.Substring(6).Trim(), NumberStyles.Float, CultureInfo.InvariantCulture, out upperOpt))
                        return ErrJson("upper parse: '" + t.Substring(6).Trim() + "' is not a number");
                    haveUpper = true;
                }
                else if (t.StartsWith("lower=", StringComparison.OrdinalIgnoreCase))
                {
                    if (!double.TryParse(t.Substring(6).Trim(), NumberStyles.Float, CultureInfo.InvariantCulture, out lowerOpt))
                        return ErrJson("lower parse: '" + t.Substring(6).Trim() + "' is not a number");
                    haveLower = true;
                }
            }
            if (!clear && (haveUpper || haveLower))
                return ErrJson("upper=/lower= are clear-route options: pass 'clear' as the fit code to revert the dimension to a plain bilateral tolerance");

            // locate the dimension(s) (2026-11-15 shift 30: batch addressing -
            // the token may be a comma-separated list of dim:<row>/dim:a-b
            // ranges/names). Every address must resolve BEFORE anything is
            // applied; one undo mark covers the whole batch so a mid-batch
            // failure rolls everything back.
            string dimErr;
            List<DimTarget> targets = ResolveDimsForFit(token, out dimErr);
            if (targets == null || targets.Count == 0) return ErrJson(dimErr);

            NXOpen.Session.UndoMarkId mark =
                _session.SetUndoMark(NXOpen.Session.MarkVisibility.Visible,
                                     clear ? "Clear Dimension Fit" : "Set Dimension Fit");

            if (clear)
            {
                // Per-dim default deviations = whatever NX currently computes
                // for that dimension's fit (hole-basis codes carry exact table
                // values in Upper/LowerMetricToleranceValue); upper=/lower=
                // override for every dimension in the batch.
                var perDim = new System.Text.StringBuilder();
                string singleWarn = "";
                string singleFitTxt = "";
                bool failed = false;
                string failWhy = "";
                for (int i = 0; i < targets.Count; i++)
                {
                    NXOpen.Annotations.Dimension t = targets[i].Dim;
                    double up = 0.0, lo = 0.0;
                    try { up = t.UpperMetricToleranceValue; } catch { }
                    try { lo = t.LowerMetricToleranceValue; } catch { }
                    if (haveUpper) up = upperOpt;
                    if (haveLower) lo = lowerOpt;

                    var sb = new System.Text.StringBuilder();
                    // Display side first (LinearTolerance) - same dual-layer
                    // convention as ApplyFitTolerance (shift-27 trap 1), just
                    // the reverse direction.
                    try
                    {
                        NXOpen.Annotations.ILinearTolerance ltObj = (NXOpen.Annotations.ILinearTolerance)t;
                        NXOpen.Annotations.LinearTolerance lt = ltObj.GetTolerance();
                        lt.ToleranceType = NXOpen.Annotations.ToleranceType.BilateralTwoLines;
                        lt.SetUpperToleranceMm(new NXOpen.Annotations.Value(up, null, 0));
                        lt.SetLowerToleranceMm(new NXOpen.Annotations.Value(lo, null, 0));
                        ltObj.SetTolerance(lt);
                    }
                    catch (Exception et) { sb.Append("ltErr:" + et.Message + ";"); }
                    // Tolerance decimals: minimal count that round-trips both
                    // values, so a cleared +0.021 keeps rendering as +0.021
                    // instead of collapsing to +0.0 at 1 decimal.
                    int dec = DecimalsNeeded(up, lo);
                    try { t.ToleranceDecimalPlaces = dec; } catch (Exception e) { sb.Append("decErr:" + e.Message + ";"); }
                    try { t.MetricToleranceDecimalPlaces = dec; } catch { }

                    string tt = ""; try { tt = t.ToleranceType.ToString(); } catch { }
                    double rup = 0.0, rlo = 0.0;
                    try { rup = t.UpperMetricToleranceValue; rlo = t.LowerMetricToleranceValue; } catch { }
                    string fitTxt = FitEcho(t);
                    if (tt == "LimitsAndFits")
                    {
                        // the revert did not take - roll the WHOLE batch back
                        // so every dimension keeps its previous presentation
                        failed = true;
                        failWhy = "fit clear did not take on '" + targets[i].Addr
                                  + "' (type still LimitsAndFits)";
                    }
                    if (targets.Count > 1)
                    {
                        if (perDim.Length > 0) perDim.Append("; ");
                        perDim.Append(targets[i].Addr + ": tol=+" + F(rup) + "/" + F(rlo) + " type=" + tt);
                        if (!string.IsNullOrEmpty(fitTxt)) perDim.Append(" WARN_fit_echo=" + fitTxt);
                        if (sb.Length > 0) perDim.Append(" warn=" + sb.ToString());
                    }
                    else
                    {
                        singleWarn = sb.ToString();
                        singleFitTxt = fitTxt;
                    }
                    if (failed) break;
                }
                if (failed)
                {
                    try { _session.UndoToMark(mark, null); } catch { }
                    return ErrJson(failWhy);
                }

                foreach (NXOpen.Drawings.DrawingSheet sh in _part.DrawingSheets.ToArray())
                {
                    try { ForceUpdateSheet(sh); } catch { }
                }
                if (targets.Count > 1)
                {
                    return OkJson("dimension", token,
                        "fit cleared on " + targets.Count + " dimension(s): " + perDim.ToString()
                        + " [addr=" + token + "]");
                }
                NXOpen.Annotations.Dimension best = targets[0].Dim;
                string jid = ""; try { jid = best.JournalIdentifier; } catch { }
                string resp = "fit cleared";
                {
                    // single-dimension response keeps the shift-29 format
                    string tt1 = ""; try { tt1 = best.ToleranceType.ToString(); } catch { }
                    double rup1 = 0.0, rlo1 = 0.0;
                    try { rup1 = best.UpperMetricToleranceValue; rlo1 = best.LowerMetricToleranceValue; } catch { }
                    resp = "fit cleared tol=+" + F(rup1) + "/" + F(rlo1) + " type=" + tt1;
                }
                if (!string.IsNullOrEmpty(singleFitTxt)) resp += " WARN_fit_echo=" + singleFitTxt;
                if (singleWarn.Length > 0) resp += " warn=" + singleWarn;
                return OkJson("dimension", token,
                    resp + " [addr=" + token + " jid=" + jid + "]");
            }

            // set route: validate the fit code first - a bad code is a caller
            // error and must leave the existing dimension untouched.
            FitToleranceOpts fit = new FitToleranceOpts();
            fit.Code = codeTok;
            fit.Show = showOpt;
            string fitErr = ValidateFitOpts(fit);
            if (fitErr != null) return ErrJson("fit parse: " + fitErr);

            // apply through the same helper as the create-dimension fit
            // path (LinearTolerance display side + dimension-level numeric
            // side - shift-27 trap 1), once per batch target.
            string diagAll = "";
            for (int i = 0; i < targets.Count; i++)
            {
                NXOpen.Annotations.Dimension t = targets[i].Dim;
                string diag = ApplyFitTolerance(t, fit);
                if (diag.StartsWith("fit parse:"))
                {
                    try { _session.UndoToMark(mark, null); } catch { }
                    return ErrJson(diag);
                }
                if (diag.Length > 0) Log("fit warn: " + diag);
                if (diag.Length > 0 && diagAll.Length == 0) diagAll = diag;
            }

            foreach (NXOpen.Drawings.DrawingSheet sh in _part.DrawingSheets.ToArray())
            {
                try { ForceUpdateSheet(sh); } catch { }
            }
            // Per-dim echo AFTER ForceUpdateSheet (live 2026-11-15: collected
            // before the update it quoted the STALE deviations - H7's
            // +0.021/0 instead of the recomputed H8 +0.033/0; NX recomputes
            // the table values when the sheet updates, exactly why the
            // single route reads back after its update loop).
            var perDim2 = new System.Text.StringBuilder();
            for (int i = 0; i < targets.Count; i++)
            {
                if (perDim2.Length > 0) perDim2.Append("; ");
                perDim2.Append(targets[i].Addr + ": "
                    + FitEcho(targets[i].Dim)
                    + FitCalcEcho(targets[i].Dim, fit.Code, 0.0, 0.0));
            }
            if (targets.Count > 1)
            {
                // Batch echo: the caller's token back in "dimension" (space-
                // free, so it can be fed into the next call); per-dim segments
                // carry fit + calc echoes keyed by the address AS TYPED.
                return OkJson("dimension", token,
                    "fit set on " + targets.Count + " dimension(s) " + fit.Code
                    + ": " + perDim2.ToString()
                    + (diagAll.Length > 0 ? " warn=" + diagAll : "")
                    + " [addr=" + token + "]");
            }
            NXOpen.Annotations.Dimension bestSet = targets[0].Dim;
            string jid2 = ""; try { jid2 = bestSet.JournalIdentifier; } catch { }
            string fitTxt2 = FitEcho(bestSet);
            // Echo the caller's address back in "dimension" (space-free, so it
            // can be fed into the next call) and the live jid in the message
            // (informational only - it drifts as dimensions come and go).
            return OkJson("dimension", token,
                "fit set " + fitTxt2
                + FitCalcEcho(bestSet, fit.Code, 0.0, 0.0)
                + (diagAll.Length > 0 ? " warn=" + diagAll : "")
                + " [addr=" + token + " jid=" + jid2 + "]");
        }
        catch (Exception e)
        {
            return ErrJson("set_dimension_fit failed: " + e.Message);
        }
    }

    // Resolves a dimension by token for the fit-edit tools: exact jid/name
    // match first, then dim:<row> (0-based, same enumeration order as
    // nx_list_dimensions). Returns null with err set when nothing matches.
    private static NXOpen.Annotations.Dimension ResolveDimForFit(string token, out string err)
    {
        err = null;
        NXOpen.Annotations.Dimension best = null;
        NXOpen.Annotations.Dimension[] all = null;
        try { all = _part.Dimensions.ToArray(); } catch { }
        if (all != null)
        {
            foreach (NXOpen.Annotations.Dimension d in all)
                if (AnnotationMatches(d, token)) { best = d; break; }
            if (best == null && token.Contains(":"))
            {
                string[] kv = token.Split(':');
                int idx;
                if (kv.Length == 2 && kv[0].Trim().ToLowerInvariant() == "dim"
                    && int.TryParse(kv[1], NumberStyles.Integer, CultureInfo.InvariantCulture, out idx))
                {
                    if (idx >= 0 && idx < all.Length) best = all[idx];
                    else err = "dim:index out of range: " + token + " (have " + all.Length + " dimensions; the index is the 0-based nx_list_dimensions row)";
                }
            }
        }
        if (best == null && err == null)
            err = "no dimension matched: " + token + " (use dim:<row> - the 0-based nx_list_dimensions row - or the dimension name; NX jids contain spaces and cannot cross the pipe)";
        return best;
    }

    // One batch target: the address AS TYPED (echoed back in the per-dim
    // results) plus the resolved dimension.
    private class DimTarget
    {
        public string Addr;
        public NXOpen.Annotations.Dimension Dim;
    }

    // Expands a batch address token into single addresses (2026-11-15
    // shift 30): "dim:0,2,5" -> dim:0/dim:2/dim:5, "dim:0-3" ->
    // dim:0..dim:3 inclusive; names pass through; a lone address expands to
    // itself so the single-dimension route shares this path. Throws
    // ArgumentException with a caller-visible message on malformed input.
    // Caveat: a dimension NAME containing ',' or a "dim:a-b" shape is not
    // batch-addressable - name the dimensions without those characters.
    private static List<string> ExpandDimAddresses(string token)
    {
        var outList = new List<string>();
        foreach (string raw in token.Split(','))
        {
            string a = raw.Trim();
            if (a.Length == 0)
                throw new ArgumentException("empty address in batch token: '" + token + "'");
            string la = a.ToLowerInvariant();
            if (la.StartsWith("dim:") && a.IndexOf('-') > 4)
            {
                string[] ab = a.Substring(4).Split('-');
                int ia, ib;
                if (ab.Length == 2
                    && int.TryParse(ab[0].Trim(), NumberStyles.Integer, CultureInfo.InvariantCulture, out ia)
                    && int.TryParse(ab[1].Trim(), NumberStyles.Integer, CultureInfo.InvariantCulture, out ib))
                {
                    if (ia < 0 || ib < 0 || ia > ib)
                        throw new ArgumentException("bad dim range '" + a + "' (want dim:<a>-<b> with 0 <= a <= b)");
                    for (int i = ia; i <= ib; i++) outList.Add("dim:" + i);
                    continue;
                }
            }
            outList.Add(a);
        }
        if (outList.Count == 0)
            throw new ArgumentException("empty batch token");
        return outList;
    }

    // Batch resolve for the fit-edit tools (2026-11-15 shift 30): expand the
    // token, resolve every single address, fail the WHOLE call when any
    // address misses - all-or-nothing, because a partial fit sweep leaves
    // the drawing half-edited and the caller cannot tell which rows moved.
    private static List<DimTarget> ResolveDimsForFit(string token, out string err)
    {
        err = null;
        List<string> addrs;
        try { addrs = ExpandDimAddresses(token); }
        catch (ArgumentException e) { err = e.Message; return null; }
        var targets = new List<DimTarget>();
        foreach (string addr in addrs)
        {
            string e1;
            NXOpen.Annotations.Dimension d = ResolveDimForFit(addr, out e1);
            if (d == null)
            {
                // Single-address tokens keep the bare ResolveDimForFit error
                // (same wording as shift 29); the "batch resolve failed at"
                // prefix only appears when several addresses were requested.
                err = (addrs.Count > 1)
                    ? "batch resolve failed at '" + addr + "': " + e1
                    : e1;
                return null;
            }
            targets.Add(new DimTarget { Addr = addr, Dim = d });
        }
        return targets;
    }

    // Minimal decimal count (1..4) that represents both tolerance values
    // without rounding loss; 4 as the fallback. Used by the fit-clear route
    // so a computed deviation like +0.021 survives the bilateral display.
    private static int DecimalsNeeded(double a, double b)
    {
        for (int d = 1; d <= 4; d++)
        {
            if (Math.Abs(Math.Round(a, d) - a) < 1e-9 && Math.Abs(Math.Round(b, d) - b) < 1e-9)
                return d;
        }
        return 4;
    }

    // nx_list_annotations
    // Read back the non-dimension annotations of a drawing, so an agent can
    // understand an existing 2D process drawing beyond just sizes:
    //   NOTE  - drafting / technical-requirement text   (Part.Notes -> GetText)
    //   GDT   - geometric tolerance                     (Part.Gdts -> GetFcfFrameData)
    //   ROUGH - surface finish symbols                  (Annotations.DraftingSurfaceFinishSymbols)
    private static string ListAnnotations(string[] parts)
    {
        try
        {
            if (_part == null) return ErrJson("no active part");
            var items = new List<string>();

            // ---- 1. notes (technical requirement text) ----
            try
            {
                foreach (NXOpen.Annotations.Note n in _part.Notes.ToArray())
                {
                    string ji = "";
                    try { ji = n.JournalIdentifier; } catch { }
                    string txt = "";
                    try
                    {
                        string[] lines = n.GetText();
                        if (lines != null) txt = string.Join(" / ", lines);
                    }
                    catch { }
                    txt = txt.Replace("\r", " ").Replace("\n", " ").Trim();
                    items.Add("NOTE|" + ji + "|" + txt);
                }
            }
            catch { }

            // ---- 2. geometric dimensioning & tolerancing ----
            try
            {
                foreach (NXOpen.Annotations.Gdt g in _part.Gdts.ToArray())
                {
                    string ji = "";
                    try { ji = g.JournalIdentifier; } catch { }
                    // [NX12 port] FcfFrameData.GetFrames()/GeometricCharacteristic and
                    // FcfFrame.GetTolerance()/Get*DatumReference() are all deprecated in
                    // NX10.0.0. Use the recommended drafting FCF builder instead, obtained
                    // from AnnotationManager.CreateDraftingFeatureControlFrameBuilder(Gdt).
                    NXOpen.Annotations.FeatureControlFrameBuilder fb = null;
                    try
                    {
                        fb = _part.Annotations.CreateDraftingFeatureControlFrameBuilder(g);
                        string ch = "";
                        try { ch = fb.Characteristic.ToString(); } catch { }
                        // FeatureControlFrameDataList is a builder *list* object
                        // (Length + FindItem), not a plain array.
                        NXOpen.Annotations.FeatureControlFrameDataBuilderList dataList = null;
                        try { dataList = fb.FeatureControlFrameDataList; } catch { }
                        int nFrames = 0;
                        try { if (dataList != null) nFrames = dataList.Length; } catch { }
                        if (dataList == null || nFrames <= 0)
                        {
                            items.Add("GDT|" + ji + "|" + ch + "|<no frames>");
                            continue;
                        }
                        for (int fi = 0; fi < nFrames; fi++)
                        {
                            NXOpen.Annotations.FeatureControlFrameDataBuilder d = null;
                            try { d = dataList.FindItem(fi); } catch { }
                            if (d == null) continue;
                            string tol = "";
                            try { object v = d.ToleranceValue; if (v != null) tol = v.ToString(); } catch { }
                            string d1 = "", d2 = "", d3 = "";
                            try { object r = d.PrimaryDatumReference; if (r != null) d1 = r.ToString(); } catch { }
                            try { object r = d.SecondaryDatumReference; if (r != null) d2 = r.ToString(); } catch { }
                            try { object r = d.TertiaryDatumReference; if (r != null) d3 = r.ToString(); } catch { }
                            items.Add("GDT|" + ji + "|" + ch
                                + "|tol=" + OneLine(tol)
                                + "|datum=" + OneLine(d1) + "," + OneLine(d2) + "," + OneLine(d3));
                        }
                    }
                    catch (Exception eg)
                    {
                        items.Add("GDT|" + ji + "|<read error: " + OneLine(eg.Message) + ">");
                    }
                    finally
                    {
                        if (fb != null) { try { fb.Destroy(); } catch { } }
                    }
                }
            }
            catch { }

            // ---- 3. surface finish (roughness) symbols ----
            try
            {
                NXOpen.Annotations.DraftingSurfaceFinishCollection sfs =
                    _part.Annotations.DraftingSurfaceFinishSymbols;
                foreach (NXOpen.Annotations.DraftingSurfaceFinish sf in sfs.ToArray())
                {
                    string ji = "";
                    try { ji = sf.JournalIdentifier; } catch { }
                    items.Add("ROUGH|" + ji);
                }
            }
            catch { }

            return OkJsonList("annotations", items, "found " + items.Count + " annotation(s)");
        }
        catch (Exception e)
        {
            return ErrJson("list_annotations failed: " + e.Message);
        }
    }

    private static string OneLine(string s)
    {
        if (string.IsNullOrEmpty(s)) return "";
        return s.Replace("\r", " ").Replace("\n", " ").Trim();
    }

    private static string CreatePart(string[] parts)
    {
        if (parts.Length < 2) return ErrJson("usage: nx_create_part <path>");
        string path = parts[1];
        _session = Session.GetSession();
        var lw = _session.ListingWindow;
        try { lw.Open(); } catch { }

        if (File.Exists(path)) { try { File.Delete(path); } catch { } }

        // Use NewDisplay: FileNewBuilder crashes with access violation in this
        // resident-loader context (unmanaged exception cannot be caught).
        NXOpen.Part part = _session.Parts.NewDisplay(path, Part.Units.Millimeters);
        try { _session.ApplicationSwitchImmediate("UG_APP_MODELING"); } catch { }
        _part = part;
        _partPath = path;
        ResetTaskState();
        return OkJson("part", path, "created");
    }

    private static void ResetTaskState()
    {
        _sketches.Clear();
        _sketchPlanes.Clear();
        _bodies.Clear();
        _planes.Clear();
        _axes.Clear();
        _planeFrames.Clear();
        _sketchFrames.Clear();
        _sketchCounter = 0;
        _bodyCounter = 0;
        _planeCounter = 0;
        _axisCounter = 0;
    }

    private static string SavePart()
    {
        if (_part == null) return ErrJson("no active part");
        // [NX12 fix] When a part holds drawing sheets that are not displayed at save
        // time, NX pops a MODAL "保存 CGM" warning ("CGM will be deleted, continue?").
        // NX then blocks until a human clicks, so every pipe call hangs until the
        // 300s timeout. Explicitly disabling drawing-CGM generation removes the
        // prompt. PartSaveOptions.DrawingCgmData exists since NX3.0, so it is safe
        // on NX 12.
        try { _part.SaveOptions.DrawingCgmData = false; }
        catch (Exception e) { Log("save options warn: " + e.Message); }
        _part.Save(NXOpen.BasePart.SaveComponents.False, NXOpen.BasePart.CloseAfterSave.False);
        return OkJson("saved", _part.FullPath, "saved");
    }

    private static string ReleaseTask()
    {
        // Loader stays resident. Only clear task state and restore normal
        // manual editing (NX is already interactive after each command).
        ResetTaskState();
        _part = null;
        _partPath = null;
        try { FitView(); } catch { }
        return OkJson("task state cleared; loader stays ready");
    }

    private static Plane PlaneZ(double z)
    {
        return _part.Planes.CreatePlane(
            new Point3d(0.0, 0.0, z),
            new Vector3d(0.0, 0.0, 1.0),
            SmartObject.UpdateOption.WithinModeling);
    }

    private static string CreateSketch(string[] parts)
    {
        if (_part == null) return ErrJson("no active part");
        string plane = (parts.Length > 1 ? parts[1] : "XY").Trim().ToUpperInvariant();

        // XY/XZ/YZ use the canonical principal-plane frames; PLANE_<n> reuses
        // the exact frame stored at nx_create_datum_plane time (its own local
        // axes, so sketch-local (u,v) means what the plane creation echoed).
        PlaneFrame fr;
        if (plane == "XY" || plane == "XZ" || plane == "YZ")
        {
            fr = CanonicalFrame(plane);
        }
        else if (_planeFrames.ContainsKey(plane))
        {
            fr = _planeFrames[plane];
        }
        else
        {
            string known = _planeFrames.Count > 0
                ? " (registered planes: " + string.Join(", ", new List<string>(_planeFrames.Keys).ToArray()) + ")"
                : " (no datum planes registered in this session - create one with nx_create_datum_plane)";
            return ErrJson("unknown sketch plane '" + plane
                + "' - use XY, XZ, YZ or a PLANE_<n> id from nx_create_datum_plane" + known);
        }

        _sketchCounter++;
        string id = "SKETCH_" + _sketchCounter;

        // NX 2506 does not reliably honor a bare CreatePlane(origin, normal)
        // when CreateSketchInPlaceBuilder2 commits a non-XY sketch: the sketch
        // can silently fall back to Z=0. Use an explicitly oriented fixed plane
        // and fully specify origin + horizontal axis + ExistingPlane mode.
        Point3d origin = new Point3d(fr.O[0], fr.O[1], fr.O[2]);
        Matrix3x3 fm = new Matrix3x3();
        fm.Xx = fr.X[0]; fm.Xy = fr.X[1]; fm.Xz = fr.X[2];
        fm.Yx = fr.Y[0]; fm.Yy = fr.Y[1]; fm.Yz = fr.Y[2];
        fm.Zx = fr.Z[0]; fm.Zy = fr.Z[1]; fm.Zz = fr.Z[2];
        Plane planeRef = _part.Planes.CreateFixedTypePlane(
            origin,
            fm,
            SmartObject.UpdateOption.WithinModeling);
        Direction axisRef = _part.Directions.CreateDirection(
            origin,
            new Vector3d(fr.X[0], fr.X[1], fr.X[2]),
            SmartObject.UpdateOption.WithinModeling);
        NXOpen.Point sketchOrigin = _part.Points.CreatePoint(origin);

        var b = _part.Sketches.CreateSketchInPlaceBuilder2(null);
        Sketch sk;
        try
        {
            b.PlaneReference = planeRef;
            b.AxisReference = axisRef;
            b.SketchOrigin = sketchOrigin;
            b.PlaneOption = Sketch.PlaneOption.ExistingPlane;
            b.OriginOption = OriginMethod.SpecifyPoint;
            sk = (Sketch)b.Commit();
        }
        finally
        {
            b.Destroy();
        }
        try { sk.SetName(id); } catch { }
        try { sk.Activate(Sketch.ViewReorient.True); } catch { }
        _sketches[id] = sk;
        _sketchPlanes[id] = plane;
        if (plane.StartsWith("PLANE_", StringComparison.Ordinal))
        {
            _sketchFrames[id] = fr;
            // echo the frame so the caller can verify placement before drawing
            return OkJson("sketch_id", id,
                "created plane=" + plane
                + " origin=(" + V3(fr.O[0]) + "," + V3(fr.O[1]) + "," + V3(fr.O[2]) + ")"
                + " normal=(" + V3(fr.Z[0]) + "," + V3(fr.Z[1]) + "," + V3(fr.Z[2]) + ")");
        }
        return OkJson("sketch_id", id, "created plane=" + plane);
    }

    private static string SketchLine(string[] parts)
    {
        if (parts.Length < 6) return ErrJson("usage: nx_sketch_line <sketch_id> x1 y1 x2 y2");
        var sk = GetSketch(parts[1]);
        double x1 = D(parts[2]), y1 = D(parts[3]), x2 = D(parts[4]), y2 = D(parts[5]);
        var curve = _part.Curves.CreateLine(
            SketchPoint(parts[1], x1, y1),
            SketchPoint(parts[1], x2, y2));
        sk.AddGeometry(curve, Sketch.InferConstraintsOption.InferNoConstraints);
        return OkJson("added line " + parts[2] + "," + parts[3] + " -> " + parts[4] + "," + parts[5]);
    }

    private static string SketchRectangle(string[] parts)
    {
        if (parts.Length < 6) return ErrJson("usage: nx_sketch_rectangle <sketch_id> cx cy w h");
        var sk = GetSketch(parts[1]);
        double cx = D(parts[2]), cy = D(parts[3]), w = D(parts[4]), h = D(parts[5]);
        double x1 = cx - w / 2.0, y1 = cy - h / 2.0;
        double x2 = cx + w / 2.0, y2 = cy + h / 2.0;
        AddLine(sk, parts[1], x1, y1, x2, y1);
        AddLine(sk, parts[1], x2, y1, x2, y2);
        AddLine(sk, parts[1], x2, y2, x1, y2);
        AddLine(sk, parts[1], x1, y2, x1, y1);
        return OkJson("added rectangle " + w + "x" + h + " at " + cx + "," + cy);
    }

    private static string SketchCircle(string[] parts)
    {
        if (parts.Length < 5) return ErrJson("usage: nx_sketch_circle <sketch_id> cx cy diameter");
        var sk = GetSketch(parts[1]);
        double cx = D(parts[2]), cy = D(parts[3]), dia = D(parts[4]);
        double r = dia / 2.0;
        PlaneFrame fr = FrameOf(parts[1]);
        var ell = _part.Curves.CreateEllipse(
            FramePoint(fr, cx, cy),
            FrameVector(fr, 1.0, 0.0),
            FrameVector(fr, 0.0, 1.0),
            r, r, 0.0, 2.0 * Math.PI);
        sk.AddGeometry(ell, Sketch.InferConstraintsOption.InferNoConstraints);
        return OkJson("added circle d=" + dia + " at " + cx + "," + cy);
    }

    private static string SketchArc(string[] parts)
    {
        if (parts.Length < 7) return ErrJson("usage: nx_sketch_arc <sketch_id> cx cy radius start_deg end_deg");
        var sk = GetSketch(parts[1]);
        double cx = D(parts[2]), cy = D(parts[3]), r = D(parts[4]);
        double a1 = D(parts[5]), a2 = D(parts[6]);
        double rad1 = a1 * Math.PI / 180.0;
        double rad2 = a2 * Math.PI / 180.0;
        PlaneFrame fr = FrameOf(parts[1]);
        var arc = _part.Curves.CreateArc(
            FramePoint(fr, cx, cy),
            FrameVector(fr, 1.0, 0.0),
            FrameVector(fr, 0.0, 1.0),
            r, rad1, rad2);
        sk.AddGeometry(arc, Sketch.InferConstraintsOption.InferNoConstraints);
        return OkJson("added arc r=" + r + " " + a1 + ".." + a2 + " deg at " + cx + "," + cy);
    }

    private static string FinishSketch(string[] parts)
    {
        if (parts.Length < 2) return ErrJson("usage: nx_finish_sketch <sketch_id>");
        var sk = GetSketch(parts[1]);
        try { sk.Deactivate(Sketch.ViewReorient.True, Sketch.UpdateLevel.Model); } catch { }
        return OkJson("finished " + parts[1]);
    }

    // Read a (possibly pre-existing, externally-authored) sketch and dump its
    // 2D geometry in sketch-local coordinates so an agent can faithfully
    // re-create the profile in another part. X axis = u, Y axis = w of the
    // sketch's own orientation; conversion uses Origin + Orientation so it
    // works regardless of which plane the sketch lives on.
    private static string ReadSketch(string[] parts)
    {
        if (parts.Length < 2) return ErrJson("usage: nx_read_sketch <sketch_name>");
        if (_part == null) return ErrJson("no active part");
        string token = parts[1];
        Sketch sk = null;
        foreach (Sketch s in _part.Sketches)
        {
            if (s.Name == token || s.Name.EndsWith(token) || token.EndsWith(s.Name)
                || s.Name.Contains(token) || token.Contains(s.Name))
            { sk = s; break; }
        }
        if (sk == null) return ErrJson("sketch not found: " + token);

        Point3d origin = sk.Origin;
        Matrix3x3 om = sk.Orientation.Element;
        Vector3d xAxis = new Vector3d(om.Xx, om.Xy, om.Xz);
        Vector3d yAxis = new Vector3d(om.Yx, om.Yy, om.Yz);
        Vector3d zAxis = new Vector3d(om.Zx, om.Zy, om.Zz);
        System.Func<Point3d, double> U = (p) => (p.X - origin.X) * xAxis.X + (p.Y - origin.Y) * xAxis.Y + (p.Z - origin.Z) * xAxis.Z;
        System.Func<Point3d, double> W = (p) => (p.X - origin.X) * yAxis.X + (p.Y - origin.Y) * yAxis.Y + (p.Z - origin.Z) * yAxis.Z;

        // Point on an arc/ellipse given its own CSYS matrix, center, radius, angle.
        System.Func<NXOpen.NXMatrix, Point3d, double, double, Point3d> OnCurve = (mat, ctr, r, ang) =>
        {
            Matrix3x3 eM = mat.Element;
            Vector3d ax = new Vector3d(eM.Xx, eM.Xy, eM.Xz);
            Vector3d ay = new Vector3d(eM.Yx, eM.Yy, eM.Yz);
            double ca = Math.Cos(ang), sa = Math.Sin(ang);
            return new Point3d(
                ctr.X + r * (ca * ax.X + sa * ay.X),
                ctr.Y + r * (ca * ax.Y + sa * ay.Y),
                ctr.Z + r * (ca * ax.Z + sa * ay.Z));
        };

        string plane = "XY";
        if (IsAxis(xAxis, 1, 0, 0) && IsAxis(yAxis, 0, 0, 1)) plane = "XZ";
        else if (IsAxis(xAxis, 0, 1, 0) && IsAxis(yAxis, 0, 0, 1)) plane = "YZ";
        else if (IsAxis(xAxis, 1, 0, 0) && IsAxis(yAxis, 0, 1, 0)) plane = "XY";

        var sb = new System.Text.StringBuilder();
        sb.Append("{\"ok\":true,\"sketch\":\"").Append(Esc(sk.Name)).Append("\"");
        sb.Append(",\"plane\":\"").Append(plane).Append("\"");
        sb.Append(",\"origin\":[").Append(F(origin.X)).Append(",").Append(F(origin.Y)).Append(",").Append(F(origin.Z)).Append("]");
        sb.Append(",\"xaxis\":[").Append(F(xAxis.X)).Append(",").Append(F(xAxis.Y)).Append(",").Append(F(xAxis.Z)).Append("]");
        sb.Append(",\"yaxis\":[").Append(F(yAxis.X)).Append(",").Append(F(yAxis.Y)).Append(",").Append(F(yAxis.Z)).Append("]");
        sb.Append(",\"curves\":[");
        bool first = true;
        try
        {
            foreach (object o in sk.GetAllGeometry())
            {
                NXOpen.Curve c = o as NXOpen.Curve;
                if (c == null) continue;
                if (!first) sb.Append(",");
                first = false;
                Line ln = c as Line;
                if (ln != null)
                {
                    sb.Append("{\"type\":\"line\",\"a\":[").Append(F(U(ln.StartPoint))).Append(",").Append(F(W(ln.StartPoint))).Append("]");
                    sb.Append(",\"b\":[").Append(F(U(ln.EndPoint))).Append(",").Append(F(W(ln.EndPoint))).Append("]}");
                    continue;
                }
                Arc arc = c as Arc;
                if (arc != null)
                {
                    double cx = U(arc.CenterPoint), cy = W(arc.CenterPoint);
                    Point3d sp = OnCurve(arc.Matrix, arc.CenterPoint, arc.Radius, arc.StartAngle);
                    Point3d ep = OnCurve(arc.Matrix, arc.CenterPoint, arc.Radius, arc.EndAngle);
                    double a1 = Math.Atan2(W(sp) - cy, U(sp) - cx) * 180.0 / Math.PI;
                    double a2 = Math.Atan2(W(ep) - cy, U(ep) - cx) * 180.0 / Math.PI;
                    sb.Append("{\"type\":\"arc\",\"c\":[").Append(F(cx)).Append(",").Append(F(cy)).Append("],\"r\":").Append(F(arc.Radius));
                    sb.Append(",\"a1\":").Append(F(a1)).Append(",\"a2\":").Append(F(a2)).Append("}");
                    continue;
                }
                Ellipse el = c as Ellipse;
                if (el != null)
                {
                    double cx = U(el.CenterPoint), cy = W(el.CenterPoint);
                    bool isCircle = Math.Abs(el.MajorRadius - el.MinorRadius) < 1e-6;
                    double span = Math.Abs(el.EndAngle - el.StartAngle);
                    if (isCircle && span >= 2.0 * Math.PI - 1e-3)
                    {
                        sb.Append("{\"type\":\"circle\",\"c\":[").Append(F(cx)).Append(",").Append(F(cy)).Append("],\"d\":").Append(F(2.0 * el.MajorRadius)).Append("}");
                    }
                    else
                    {
                        Point3d sp = OnCurve(el.Matrix, el.CenterPoint, el.MajorRadius, el.StartAngle);
                        Point3d ep = OnCurve(el.Matrix, el.CenterPoint, el.MajorRadius, el.EndAngle);
                        double a1 = Math.Atan2(W(sp) - cy, U(sp) - cx) * 180.0 / Math.PI;
                        double a2 = Math.Atan2(W(ep) - cy, U(ep) - cx) * 180.0 / Math.PI;
                        sb.Append("{\"type\":\"arc\",\"c\":[").Append(F(cx)).Append(",").Append(F(cy)).Append("],\"r\":").Append(F(el.MajorRadius));
                        sb.Append(",\"a1\":").Append(F(a1)).Append(",\"a2\":").Append(F(a2)).Append("}");
                    }
                    continue;
                }
                sb.Append("{\"type\":\"unknown\"}");
            }
        }
        catch (Exception e) { sb.Append("{\"type\":\"read_error\",\"msg\":\"").Append(Esc(e.Message)).Append("\"}"); }
        sb.Append("]}");
        return sb.ToString();
    }

    private static bool IsAxis(Vector3d v, double x, double y, double z)
    {
        return Math.Abs(v.X - x) < 0.01 && Math.Abs(v.Y - y) < 0.01 && Math.Abs(v.Z - z) < 0.01;
    }

    private static string Extrude(string[] parts)
    {
        if (parts.Length < 3) return ErrJson("usage: nx_extrude <sketch_id> <distance> [reverse] [start_offset] [create|subtract] [body_id]");
        var sk = GetSketch(parts[1]);
        double dist = D(parts[2]);
        bool reverse = parts.Length > 3 && parts[3] == "1";
        double startOff = parts.Length > 4 ? D(parts[4]) : 0.0;
        string op = parts.Length > 5 ? parts[5] : "create";
        Body target = null;
        if (parts.Length > 6 && _bodies.ContainsKey(parts[6])) target = _bodies[parts[6]];

        var bt = op == "subtract"
            ? BooleanOperation.BooleanType.Subtract
            : (target != null
                ? BooleanOperation.BooleanType.Unite
                : BooleanOperation.BooleanType.Create);

        var section = _part.Sections.CreateSection();
        var rule = _part.ScRuleFactory.CreateRuleCurveFeature(new Feature[] { sk.Feature });
        section.AddToSection(
            new SelectionIntentRule[] { rule }, null, null, null,
            new Point3d(0.0, 0.0, 0.0), Section.Mode.Create, false);

        Vector3d axis = FrameExtrudeAxis(parts[1]);
        if (reverse) axis = new Vector3d(-axis.X, -axis.Y, -axis.Z);
        var dir = _part.Directions.CreateDirection(
            new Point3d(0.0, 0.0, 0.0), axis,
            SmartObject.UpdateOption.WithinModeling);

        var b = _part.Features.CreateExtrudeBuilder(null);
        Feature feature;
        try
        {
            b.Section = section;
            b.Direction = dir;
            b.Limits.StartExtend.Value.RightHandSide = startOff.ToString("0.###", CultureInfo.InvariantCulture);
            b.Limits.EndExtend.Value.RightHandSide = (startOff + dist).ToString("0.###", CultureInfo.InvariantCulture);
            b.BooleanOperation.Type = bt;
            if (target != null)
            {
                b.BooleanOperation.SetTargetBodies(new Body[] { target });
            }
            b.AllowSelfIntersectingSection(true);
            feature = b.CommitFeature();
        }
        finally
        {
            b.Destroy();
        }

        // identify body: last body of the part
        Body[] bodies = _part.Bodies.ToArray();
        Body newBody = null;
        if (bodies.Length > 0) newBody = bodies[bodies.Length - 1];
        if (bt != BooleanOperation.BooleanType.Subtract && newBody != null)
        {
            _bodyCounter++;
            string bid = "BODY_" + _bodyCounter;
            _bodies[bid] = newBody;
            try { newBody.SetName(bid); } catch { }
            return OkJson("body_id", bid, "extruded " + dist + (reverse ? " (rev)" : ""));
        }
        return OkJson("extruded subtract ok");
    }

    private static string Revolve(string[] parts)
    {
        if (parts.Length < 7) return ErrJson("usage: nx_revolve <sketch_id> <ax> <ay> <bx> <by> <angle> [reverse]");
        var sk = GetSketch(parts[1]);
        double ax = D(parts[2]), ay = D(parts[3]);
        double bx = D(parts[4]), by = D(parts[5]);
        double angle = D(parts[6]);
        bool reverse = parts.Length > 7 && parts[7] == "1";

        double vx = bx - ax, vy = by - ay;
        double len = Math.Sqrt(vx * vx + vy * vy);
        if (len < 1e-9) return ErrJson("revolve axis has zero length");
        vx /= len; vy /= len;
        if (reverse) { vx = -vx; vy = -vy; }

        var section = _part.Sections.CreateSection();
        var rule = _part.ScRuleFactory.CreateRuleCurveFeature(new Feature[] { sk.Feature });
        section.AddToSection(
            new SelectionIntentRule[] { rule }, null, null, null,
            new Point3d(0.0, 0.0, 0.0), Section.Mode.Create, false);

        NXOpen.Axis axis;
        try
        {
            NXOpen.Point axisPoint = _part.Points.CreatePoint(SketchPoint(parts[1], ax, ay));
            NXOpen.Direction axisDir = _part.Directions.CreateDirection(
                axisPoint, FrameVector(FrameOf(parts[1]), vx, vy));
            axis = _part.Axes.CreateAxis(axisPoint, axisDir, SmartObject.UpdateOption.WithinModeling);
        }
        catch (Exception e) { return ErrJson("revolve[axis] failed: " + e.Message); }

        var b = _part.Features.CreateRevolveBuilder(null);
        Feature feature;
        try
        {
            b.Section = section;
            b.Axis = axis;
            b.Limits.StartExtend.Value.RightHandSide = "0";
            b.Limits.EndExtend.Value.RightHandSide = angle.ToString("0.###", CultureInfo.InvariantCulture);
            b.BooleanOperation.Type = BooleanOperation.BooleanType.Create;
            feature = b.CommitFeature();
        }
        catch (Exception e)
        {
            try { b.Destroy(); } catch { }
            return ErrJson("revolve[commit] failed: " + e.Message);
        }
        b.Destroy();

        Body[] bodies = _part.Bodies.ToArray();
        Body newBody = null;
        if (bodies.Length > 0) newBody = bodies[bodies.Length - 1];
        if (newBody != null)
        {
            _bodyCounter++;
            string bid = "BODY_" + _bodyCounter;
            _bodies[bid] = newBody;
            try { newBody.SetName(bid); } catch { }
            return OkJson("body_id", bid, "revolved " + angle + " deg");
        }
        return ErrJson("revolve produced no body");
    }

    // nx_create_sweep <section_sketch_id> <guide_sketch_id> [sign=create|unite|subtract] [target=BODY_n] [first=off] [second=off]
    // Sweep (扫掠): a closed section sketch swept along a guide sketch
    // (SweepAlongGuideBuilder - the NXOpen route; NX12 has NO public
    // SlotBuilder-style FeatureCollection factory for it other than
    // CreateSweepAlongGuideBuilder, reflection-probed 2026-11-12). Section
    // and guide reuse the same CreateRuleCurveFeature section plumbing as
    // extrude/revolve, so both operands are sketch ids from
    // nx_create_sketch. Body comes back registered as BODY_<n> (Create /
    // Unite); subtract keeps the target id.
    private static string SweepCmd(string[] parts)
    {
        if (_part == null) return ErrJson("no active part");
        if (parts.Length < 3)
            return ErrJson("usage: nx_create_sweep <section_sketch_id> <guide_sketch_id> "
                + "[sign=create|unite|subtract] [target=BODY_n] [first=off] [second=off]");
        string sign = "create";
        Body target = null;
        double firstOff = double.NaN, secondOff = double.NaN;
        for (int i = 3; i < parts.Length; i++)
        {
            string p = parts[i];
            if (p.StartsWith("sign=")) sign = p.Substring(5).Trim().ToLowerInvariant();
            else if (p.StartsWith("target="))
            {
                try { target = ResolveBodyStrict(p.Substring(7), "target"); }
                catch (Exception e) { return ErrJson(e.Message); }
            }
            else if (p.StartsWith("first=")) { if (!double.TryParse(p.Substring(6), NumberStyles.Float, CultureInfo.InvariantCulture, out firstOff)) return ErrJson("bad first= offset"); }
            else if (p.StartsWith("second=")) { if (!double.TryParse(p.Substring(7), NumberStyles.Float, CultureInfo.InvariantCulture, out secondOff)) return ErrJson("bad second= offset"); }
            else return ErrJson("unknown option: " + p);
        }
        if (sign != "create" && sign != "unite" && sign != "subtract")
            return ErrJson("sign must be create|unite|subtract");
        if (sign != "create" && target == null)
            return ErrJson("sign=" + sign + " needs target=BODY_n");

        Sketch secSk = GetSketch(parts[1]);
        Sketch guiSk = GetSketch(parts[2]);

        double volBefore = 0.0;
        if (target != null) volBefore = SolidsVolume(new Body[] { target });

        var b = _part.Features.CreateSweepAlongGuideBuilder(null);
        Feature feature;
        try
        {
            // Section/Guide are read-only properties on this builder - the
            // builder owns pre-created Section objects; add curve rules to
            // them (same CreateRuleCurveFeature plumbing as extrude).
            var section = b.Section;
            var ruleS = _part.ScRuleFactory.CreateRuleCurveFeature(new Feature[] { secSk.Feature });
            section.AddToSection(
                new SelectionIntentRule[] { ruleS }, null, null, null,
                new Point3d(0.0, 0.0, 0.0), Section.Mode.Create, false);
            var guide = b.Guide;
            var ruleG = _part.ScRuleFactory.CreateRuleCurveFeature(new Feature[] { guiSk.Feature });
            guide.AddToSection(
                new SelectionIntentRule[] { ruleG }, null, null, null,
                new Point3d(0.0, 0.0, 0.0), Section.Mode.Create, false);
            b.ChainingTolerance = 0.001;
            b.DistanceTolerance = 0.001;
            if (sign == "unite") b.BooleanOperation.Type = BooleanOperation.BooleanType.Unite;
            else if (sign == "subtract") b.BooleanOperation.Type = BooleanOperation.BooleanType.Subtract;
            else b.BooleanOperation.Type = BooleanOperation.BooleanType.Create;
            if (target != null)
                b.BooleanOperation.SetTargetBodies(new Body[] { target });
            if (!double.IsNaN(firstOff))
                b.FirstOffset.RightHandSide = firstOff.ToString("0.###", CultureInfo.InvariantCulture);
            if (!double.IsNaN(secondOff))
                b.SecondOffset.RightHandSide = secondOff.ToString("0.###", CultureInfo.InvariantCulture);
            try { feature = b.CommitFeature(); }
            catch (Exception e) { return ErrJson("sweep[commit] failed: " + e.Message); }
        }
        finally { try { b.Destroy(); } catch { } }

        if (sign == "subtract")
        {
            Body after = target;
            double volAfter = SolidsVolume(new Body[] { after });
            if (Math.Abs(volAfter - volBefore) <= Math.Max(1e-6, volBefore * 1e-9))
                return ErrJson("sweep subtract had no effect (volume unchanged)");
            return OkJson("body_id", BodyIdOf(target),
                "swept subtract ok, volume " + V3(volBefore) + "->" + V3(volAfter) + " mm3");
        }
        Body[] bodies = _part.Bodies.ToArray();
        Body newBody = (bodies.Length > 0) ? bodies[bodies.Length - 1] : null;
        if (newBody == null) return ErrJson("sweep produced no body");
        _bodyCounter++;
        string bid = "BODY_" + _bodyCounter;
        _bodies[bid] = newBody;
        try { newBody.SetName(bid); } catch { }
        return OkJson("body_id", bid, "swept " + V3(SolidsVolume(new Body[] { newBody })) + " mm3");
    }

    // nx_create_loft <sketch1> <sketch2> [sketch3...] [sheet=1] [closed_v=1]
    // Loft (放样 = Through Curves): 2+ section sketches blended into a
    // body/sheet (ThroughCurvesBuilder, reflection-probed 2026-11-12).
    // Sections are appended in the order given - the section order defines
    // the loft direction. BodyPreference defaults to Solid; sheet=1 gives a
    // sheet body instead. New body registers as BODY_<n>.
    private static string LoftCmd(string[] parts)
    {
        if (_part == null) return ErrJson("no active part");
        if (parts.Length < 3)
            return ErrJson("usage: nx_create_loft <sketch1> <sketch2> [sketch3...] [sheet=1] [closed_v=1]");
        bool sheet = false, closedV = false;
        var sketchIds = new System.Collections.Generic.List<string>();
        for (int i = 1; i < parts.Length; i++)
        {
            string p = parts[i];
            if (p == "sheet=1") sheet = true;
            else if (p == "sheet=0") sheet = false;
            else if (p == "closed_v=1") closedV = true;
            else if (p == "closed_v=0") closedV = false;
            else if (p.Contains("=")) return ErrJson("unknown option: " + p);
            else sketchIds.Add(p);
        }
        if (sketchIds.Count < 2)
            return ErrJson("loft needs at least 2 section sketches");

        var b = _part.Features.CreateThroughCurvesBuilder(null);
        Feature feature;
        try
        {
            foreach (string sid in sketchIds)
            {
                Sketch sk = GetSketch(sid);
                var section = _part.Sections.CreateSection();
                var rule = _part.ScRuleFactory.CreateRuleCurveFeature(new Feature[] { sk.Feature });
                section.AddToSection(
                    new SelectionIntentRule[] { rule }, null, null, null,
                    new Point3d(0.0, 0.0, 0.0), Section.Mode.Create, false);
                b.SectionsList.Append(section);
            }
            b.BodyPreference = sheet
                ? ThroughCurvesBuilder.BodyPreferenceTypes.Sheet
                : ThroughCurvesBuilder.BodyPreferenceTypes.Solid;
            if (closedV) b.ClosedInV = true;
            try { feature = b.CommitFeature(); }
            catch (Exception e) { return ErrJson("loft[commit] failed: " + e.Message); }
        }
        finally { try { b.Destroy(); } catch { } }

        Body[] bodies = _part.Bodies.ToArray();
        Body newBody = (bodies.Length > 0) ? bodies[bodies.Length - 1] : null;
        if (newBody == null) return ErrJson("loft produced no body");
        _bodyCounter++;
        string bid = "BODY_" + _bodyCounter;
        _bodies[bid] = newBody;
        try { newBody.SetName(bid); } catch { }
        return OkJson("body_id", bid,
            "lofted " + sketchIds.Count + " sections, volume " + V3(SolidsVolume(new Body[] { newBody })) + " mm3");
    }

    private static string Mirror(string[] parts)
    {
        if (parts.Length < 3) return ErrJson("usage: nx_mirror <body_id> <XY|XZ|YZ|PLANE_n> [offset]");
        Body body = GetBody(parts[1]);
        string planeName = parts[2].Trim().ToUpperInvariant();
        double offset = parts.Length > 3 ? D(parts[3]) : 0.0;

        Point3d origin;
        Vector3d mx, my, mz;
        PlaneFrame fr;
        if (_planeFrames.TryGetValue(planeName, out fr))
        {
            // registered datum plane: mirror about the plane as created;
            // offset shifts along the plane's own normal (same convention as
            // the axis-parallel planes below)
            origin = new Point3d(
                fr.O[0] + offset * fr.Z[0],
                fr.O[1] + offset * fr.Z[1],
                fr.O[2] + offset * fr.Z[2]);
            mx = new Vector3d(fr.X[0], fr.X[1], fr.X[2]);
            my = new Vector3d(fr.Y[0], fr.Y[1], fr.Y[2]);
            mz = new Vector3d(fr.Z[0], fr.Z[1], fr.Z[2]);
        }
        else switch (planeName)
        {
            case "XY":
                origin = new Point3d(0.0, 0.0, offset);
                mx = new Vector3d(1, 0, 0); my = new Vector3d(0, 1, 0); mz = new Vector3d(0, 0, 1);
                break;
            case "XZ":
                origin = new Point3d(0.0, offset, 0.0);
                mx = new Vector3d(0, 0, 1); my = new Vector3d(1, 0, 0); mz = new Vector3d(0, 1, 0);
                break;
            case "YZ":
                origin = new Point3d(offset, 0.0, 0.0);
                mx = new Vector3d(0, 1, 0); my = new Vector3d(0, 0, 1); mz = new Vector3d(1, 0, 0);
                break;
            default:
            {
                string known = _planeFrames.Count > 0
                    ? " (registered planes: " + string.Join(", ", new List<string>(_planeFrames.Keys).ToArray()) + ")"
                    : " (no datum planes registered in this session)";
                return ErrJson("unknown mirror plane '" + planeName
                    + "' - use XY, XZ, YZ or a PLANE_<n> id from nx_create_datum_plane" + known);
            }
        }
        var m = new Matrix3x3();
        m.Xx = mx.X; m.Xy = mx.Y; m.Xz = mx.Z;
        m.Yx = my.X; m.Yy = my.Y; m.Yz = my.Z;
        m.Zx = mz.X; m.Zy = mz.Y; m.Zz = mz.Z;

        var before = new HashSet<Tag>();
        foreach (Body b in _part.Bodies) before.Add(b.Tag);

        DatumPlane datumPlane;
        var mb = _part.Features.CreateMirrorBodyBuilder(null);
        try
        {
            datumPlane = _part.Datums.CreateFixedDatumPlane(origin, m);
            mb.MirrorBodyList.SetArray(new Body[] { body });
            mb.Plane.SetValue(datumPlane, null, new Point3d(0.0, 0.0, 0.0));
            // [NX12 port] MirrorBodyBuilder.DeleteSourceBody does NOT exist in NX 12
            // (the member list in NXOpen.xml for NX 12 has no such property; it was
            // introduced in a later release). NX 12's Mirror Body keeps the source
            // body by default, which already matches the intended `false` semantics.
            // mb.DeleteSourceBody = false;
            mb.CommitFeature();
        }
        catch (Exception e)
        {
            try { mb.Destroy(); } catch { }
            return ErrJson("mirror failed: " + e.Message);
        }
        mb.Destroy();

        Body newBody = null;
        foreach (Body b in _part.Bodies)
        {
            if (!before.Contains(b.Tag)) { newBody = b; break; }
        }
        if (newBody != null)
        {
            _bodyCounter++;
            string bid = "BODY_" + _bodyCounter;
            _bodies[bid] = newBody;
            try { newBody.SetName(bid); } catch { }
            return OkJson("body_id", bid, "mirrored about " + planeName);
        }
        return ErrJson("mirror produced no new body");
    }

    private static string LinearPattern(string[] parts)
    {
        if (parts.Length < 5)
            return ErrJson("usage: nx_linear_pattern <body_id> <X|Y|Z> <count> <spacing> [reverse]");
        Body body = GetBody(parts[1]);
        string dirName = parts[2].ToUpperInvariant();
        int count;
        double spacing;
        if (!int.TryParse(parts[3], NumberStyles.Integer, CultureInfo.InvariantCulture, out count))
            return ErrJson("count must be an integer >= 2");
        if (!double.TryParse(parts[4], NumberStyles.Float, CultureInfo.InvariantCulture, out spacing))
            return ErrJson("bad spacing");
        bool reverse = parts.Length > 5 && parts[5] == "1";
        if (count < 2) return ErrJson("count must be >= 2");
        if (double.IsNaN(spacing) || double.IsInfinity(spacing) || spacing <= 0.0)
            return ErrJson("spacing must be > 0");

        Vector3d vec;
        switch (dirName)
        {
            case "X": vec = new Vector3d(1, 0, 0); break;
            case "Y": vec = new Vector3d(0, 1, 0); break;
            case "Z": vec = new Vector3d(0, 0, 1); break;
            default: return ErrJson("direction must be X, Y or Z");
        }

        var before = new HashSet<Tag>();
        foreach (Body b in _part.Bodies) before.Add(b.Tag);

        // Linear pattern via Move-Object copy: NumberOfCopies is the number of
        // NEW instances (excluding the seed), each translated by `spacing` along
        // the direction vector, so count/spacing/reverse semantics are exact and
        // every copy is an independent non-associative body.
        var mb = _part.BaseFeatures.CreateMoveObjectBuilder(null);
        try
        {
            try { mb.ObjectToMoveObject.SetArray(new NXObject[] { body }); }
            catch (Exception e) { throw new Exception("step Objects: " + e.Message, e); }
            try
            {
                mb.Associative = false;
                mb.MoveObjectResult = MoveObjectBuilder.MoveObjectResultOptions.CopyOriginal;
                mb.NumberOfCopies = count - 1;
            }
            catch (Exception e) { throw new Exception("step Options: " + e.Message, e); }

            try
            {
                Vector3d dirVec = reverse
                    ? new Vector3d(-vec.X, -vec.Y, -vec.Z)
                    : vec;
                Direction dirObj = _part.Directions.CreateDirection(
                    new Point3d(0.0, 0.0, 0.0), dirVec,
                    SmartObject.UpdateOption.WithinModeling);
                ModlMotion motion = mb.TransformMotion;
                motion.Option = ModlMotion.Options.Distance;
                motion.DistanceVector = dirObj;
                motion.DistanceValue.RightHandSide =
                    spacing.ToString("0.###", CultureInfo.InvariantCulture);
            }
            catch (Exception e) { throw new Exception("step Motion: " + e.Message, e); }

            try { mb.Commit(); }
            catch (Exception e) { throw new Exception("step Commit: " + e.Message, e); }
        }
        catch (Exception e)
        {
            try { mb.Destroy(); } catch { }
            return ErrJson("linear pattern failed: " + e.Message);
        }
        mb.Destroy();

        var newIds = new List<string>();
        foreach (Body b in _part.Bodies)
        {
            if (!before.Contains(b.Tag))
            {
                _bodyCounter++;
                string bid = "BODY_" + _bodyCounter;
                _bodies[bid] = b;
                try { b.SetName(bid); } catch { }
                newIds.Add(bid);
            }
        }
        if (newIds.Count == 0) return ErrJson("linear pattern produced no new bodies");
        return OkJsonList("body_ids", newIds,
            "linear pattern " + count + " along " + dirName + (reverse ? " (reverse)" : ""));
    }

    private static string CircularPattern(string[] parts)
    {
        // nx_circular_pattern <body_id> <X|Y|Z> <cx> <cy> <cz> <count> <angle> [reverse]
        if (parts.Length < 8)
            return ErrJson("usage: nx_circular_pattern <body_id> <X|Y|Z> <cx> <cy> <cz> <count> <angle> [reverse]");
        Body body = GetBody(parts[1]);
        string axisName = parts[2].ToUpperInvariant();
        double cx = D(parts[3]), cy = D(parts[4]), cz = D(parts[5]);
        int count;
        double totalAngle;
        if (!int.TryParse(parts[6], NumberStyles.Integer, CultureInfo.InvariantCulture, out count))
            return ErrJson("count must be an integer >= 2");
        if (!double.TryParse(parts[7], NumberStyles.Float, CultureInfo.InvariantCulture, out totalAngle))
            return ErrJson("bad angle");
        bool reverse = parts.Length > 8 && parts[8] == "1";
        if (count < 2) return ErrJson("count must be >= 2");
        if (double.IsNaN(totalAngle) || double.IsInfinity(totalAngle)
            || totalAngle <= 0.0 || totalAngle > 360.0)
            return ErrJson("angle must be in (0, 360]");

        Vector3d axisVec;
        switch (axisName)
        {
            case "X": axisVec = new Vector3d(1, 0, 0); break;
            case "Y": axisVec = new Vector3d(0, 1, 0); break;
            case "Z": axisVec = new Vector3d(0, 0, 1); break;
            default: return ErrJson("axis must be X, Y or Z");
        }
        // Angle step semantics:
        //  - angle == 360: step = 360/count (full circle, instances at 0..360-step)
        //  - angle <  360: step = angle/(count-1) (seed at 0, last instance at `angle`)
        double stepAngle = (Math.Abs(totalAngle - 360.0) < 1e-9)
            ? totalAngle / count
            : totalAngle / (count - 1);

        var before = new HashSet<Tag>();
        foreach (Body b in _part.Bodies) before.Add(b.Tag);

        // Circular pattern by rigid rotation copy. Each copy is an independent
        // rigid rotation of the seed about the axis through `center`, by the
        // absolute angle theta_i = sign * i * stepAngle. We set the 3x3 rotation
        // matrix on the Move-Object manipulator so the solid's position AND
        // own orientation both rotate (point-to-point translation kept position
        // but never rotated the body). Matrix convention: local axes rotate by
        // theta, i.e. point P -> R * P about the pivot (WCS origin == center).
        double sign = reverse ? -1.0 : 1.0;

        for (int i = 1; i < count; i++)
        {
            double th = sign * i * stepAngle * Math.PI / 180.0;
            double c = Math.Cos(th), s = Math.Sin(th);
            Matrix3x3 mat = new Matrix3x3();
            mat.Xx = 1.0; mat.Xy = 0.0; mat.Xz = 0.0;
            mat.Yx = 0.0; mat.Yy = 1.0; mat.Yz = 0.0;
            mat.Zx = 0.0; mat.Zy = 0.0; mat.Zz = 1.0;
            switch (axisName)
            {
                case "Z": mat.Xx = c; mat.Xy = -s; mat.Yx = s; mat.Yy = c; mat.Zz = 1.0; break;
                case "X": mat.Xx = 1.0; mat.Yy = c; mat.Yz = -s; mat.Zy = s; mat.Zz = c; break;
                case "Y": mat.Xx = c; mat.Xz = s; mat.Yy = 1.0; mat.Zx = -s; mat.Zz = c; break;
            }

            var mb = _part.BaseFeatures.CreateMoveObjectBuilder(null);
            try
            {
                mb.ObjectToMoveObject.SetArray(new NXObject[] { body });
                mb.Associative = false;
                mb.MoveObjectResult = MoveObjectBuilder.MoveObjectResultOptions.CopyOriginal;
                mb.NumberOfCopies = 1;
                ModlMotion motion = mb.TransformMotion;
                motion.Option = ModlMotion.Options.Dynamic;
                motion.ManipulatorMatrix = mat;
                mb.Commit();
            }
            catch (Exception e)
            {
                try { mb.Destroy(); } catch { }
                return ErrJson("circular pattern failed at instance " + i + ": " + e.Message);
            }
            mb.Destroy();
        }

        var newIds = new List<string>();
        foreach (Body b in _part.Bodies)
        {
            if (!before.Contains(b.Tag))
            {
                _bodyCounter++;
                string bid = "BODY_" + _bodyCounter;
                _bodies[bid] = b;
                try { b.SetName(bid); } catch { }
                newIds.Add(bid);
            }
        }
        if (newIds.Count == 0) return ErrJson("circular pattern produced no new bodies");
        return OkJsonList("body_ids", newIds,
            "circular pattern " + count + " about " + axisName
            + " sweep " + totalAngle + (reverse ? " (reverse)" : ""));
    }

    private static string Hole(string[] parts)
    {
        if (parts.Length < 6) return ErrJson("usage: nx_hole <body_id> cx cy diameter depth [start_offset]");
        Body body = GetBody(parts[1]);
        double cx = D(parts[2]), cy = D(parts[3]), dia = D(parts[4]), depth = D(parts[5]);
        double startOff = parts.Length > 6 ? D(parts[6]) : 0.0;

        _sketchCounter++;
        string id = "SKETCH_HOLE_" + _sketchCounter;
        var b = _part.Sketches.CreateSketchInPlaceBuilder2(null);
        Sketch sk;
        try
        {
            sk = (Sketch)b.Commit();
        }
        finally
        {
            b.Destroy();
        }
        try { sk.SetName(id); } catch { }
        try { sk.Activate(Sketch.ViewReorient.True); } catch { }
        _sketches[id] = sk;

        double r = dia / 2.0;
        // True circle via CreateArc (was: equal-radii ellipse). Both routes
        // cut identically (probed 2026-11-11 with a 10-hole position map on
        // one plate: interior holes exact, edge-crossing holes clip to the
        // material, fully-outside holes error), but CreateArc walls are
        // analytic type-16 cylinders - nx_list_holes then reads the axis
        // direction/point back non-zero instead of a B-surface with
        // axis_uf=[0,0,0]. The hole-table rim classifier accepts Circular
        // and Elliptical edges, so nothing downstream changes.
        var circ = _part.Curves.CreateArc(
            new Point3d(cx, cy, 0.0),
            new Vector3d(1.0, 0.0, 0.0), new Vector3d(0.0, 1.0, 0.0),
            r, 0.0, 2.0 * Math.PI);
        sk.AddGeometry(circ, Sketch.InferConstraintsOption.InferNoConstraints);
        try { sk.Deactivate(Sketch.ViewReorient.True, Sketch.UpdateLevel.Model); } catch { }

        ExtrudeSketchCore(sk, startOff, startOff + depth,
            BooleanOperation.BooleanType.Subtract, body);
        return OkJson("hole d=" + dia + " depth=" + depth + " at " + cx + "," + cy);
    }

    private static string CounterboreHole(string[] parts)
    {
        if (parts.Length < 8)
            return ErrJson("usage: nx_counterbore_hole <body_id> cx cy hole_dia hole_depth cb_dia cb_depth [start_offset]");
        Body body = GetBody(parts[1]);
        double cx = D(parts[2]), cy = D(parts[3]);
        double holeDia = D(parts[4]), holeDepth = D(parts[5]);
        double cbDia = D(parts[6]), cbDepth = D(parts[7]);
        double startOff = parts.Length > 8 ? D(parts[8]) : 0.0;

        if (double.IsNaN(holeDia) || double.IsInfinity(holeDia) || holeDia <= 0)
            return ErrJson("hole_diameter must be a positive finite number");
        if (double.IsNaN(holeDepth) || double.IsInfinity(holeDepth) || holeDepth <= 0)
            return ErrJson("hole_depth must be a positive finite number");
        if (double.IsNaN(cbDia) || double.IsInfinity(cbDia) || cbDia <= 0)
            return ErrJson("counterbore_diameter must be a positive finite number");
        if (double.IsNaN(cbDepth) || double.IsInfinity(cbDepth) || cbDepth <= 0)
            return ErrJson("counterbore_depth must be > 0");
        if (cbDia <= holeDia)
            return ErrJson("counterbore_diameter must be > hole_diameter");
        if (cbDepth >= holeDepth)
            return ErrJson("counterbore_depth must be < hole_depth");

        // 1) main through hole (smaller dia, deeper)
        double rHole = holeDia / 2.0;
        _sketchCounter++;
        var b1 = _part.Sketches.CreateSketchInPlaceBuilder2(null);
        Sketch sk1;
        try { sk1 = (Sketch)b1.Commit(); }
        finally { b1.Destroy(); }
        try { sk1.SetName("SKETCH_CB_HOLE_" + _sketchCounter); } catch { }
        try { sk1.Activate(Sketch.ViewReorient.True); } catch { }
        _sketches["SKETCH_CB_HOLE_" + _sketchCounter] = sk1;
        var ellHole = _part.Curves.CreateEllipse(
            new Point3d(cx, cy, 0.0),
            new Vector3d(1.0, 0.0, 0.0), new Vector3d(0.0, 1.0, 0.0),
            rHole, rHole, 0.0, 2.0 * Math.PI);
        sk1.AddGeometry(ellHole, Sketch.InferConstraintsOption.InferNoConstraints);
        try { sk1.Deactivate(Sketch.ViewReorient.True, Sketch.UpdateLevel.Model); } catch { }
        ExtrudeSketchCore(sk1, startOff, startOff + holeDepth,
            BooleanOperation.BooleanType.Subtract, body);

        // 2) counterbore (larger dia, shallower, coaxial, from top surface down cbDepth)
        double rCb = cbDia / 2.0;
        _sketchCounter++;
        var b2 = _part.Sketches.CreateSketchInPlaceBuilder2(null);
        Sketch sk2;
        try { sk2 = (Sketch)b2.Commit(); }
        finally { b2.Destroy(); }
        try { sk2.SetName("SKETCH_CB_" + _sketchCounter); } catch { }
        try { sk2.Activate(Sketch.ViewReorient.True); } catch { }
        _sketches["SKETCH_CB_" + _sketchCounter] = sk2;
        var ellCb = _part.Curves.CreateEllipse(
            new Point3d(cx, cy, 0.0),
            new Vector3d(1.0, 0.0, 0.0), new Vector3d(0.0, 1.0, 0.0),
            rCb, rCb, 0.0, 2.0 * Math.PI);
        sk2.AddGeometry(ellCb, Sketch.InferConstraintsOption.InferNoConstraints);
        try { sk2.Deactivate(Sketch.ViewReorient.True, Sketch.UpdateLevel.Model); } catch { }
        ExtrudeSketchCore(sk2, startOff, startOff + cbDepth,
            BooleanOperation.BooleanType.Subtract, body);

        return OkJson("counterbore hole d=" + holeDia + " depth=" + holeDepth
            + " cb_d=" + cbDia + " cb_depth=" + cbDepth + " at " + cx + "," + cy);
    }

    private static string CountersinkHole(string[] parts)
    {
        if (parts.Length < 8)
            return ErrJson("usage: nx_countersink_hole <body_id> cx cy hole_dia hole_depth cs_dia cs_angle [start_offset]");
        Body body = GetBody(parts[1]);
        double cx = D(parts[2]), cy = D(parts[3]);
        double holeDia = D(parts[4]), holeDepth = D(parts[5]);
        double csDia = D(parts[6]), csAngle = D(parts[7]);
        double startOff = parts.Length > 8 ? D(parts[8]) : 0.0;

        if (double.IsNaN(holeDia) || double.IsInfinity(holeDia) || holeDia <= 0)
            return ErrJson("hole_diameter must be a positive finite number");
        if (double.IsNaN(holeDepth) || double.IsInfinity(holeDepth) || holeDepth <= 0)
            return ErrJson("hole_depth must be a positive finite number");
        if (double.IsNaN(csDia) || double.IsInfinity(csDia) || csDia <= 0)
            return ErrJson("countersink_diameter must be a positive finite number");
        if (double.IsNaN(csAngle) || double.IsInfinity(csAngle) || csAngle <= 0.0 || csAngle >= 180.0)
            return ErrJson("countersink_angle must be in (0,180)");
        if (csDia <= holeDia)
            return ErrJson("countersink_diameter must be > hole_diameter");

        // countersink depth from included angle:
        // depth = ((cs_dia - hole_dia)/2) / tan(cs_angle/2)
        double csDepth = ((csDia - holeDia) / 2.0) / Math.Tan(csAngle / 2.0 * Math.PI / 180.0);
        if (csDepth >= holeDepth)
            return ErrJson("computed countersink depth must be < hole_depth");

        // 1) main through hole (smaller dia, deeper cylinder subtract)
        double rHole = holeDia / 2.0;
        _sketchCounter++;
        var b1 = _part.Sketches.CreateSketchInPlaceBuilder2(null);
        Sketch sk1;
        try { sk1 = (Sketch)b1.Commit(); }
        finally { b1.Destroy(); }
        try { sk1.SetName("SKETCH_CS_HOLE_" + _sketchCounter); } catch { }
        try { sk1.Activate(Sketch.ViewReorient.True); } catch { }
        _sketches["SKETCH_CS_HOLE_" + _sketchCounter] = sk1;
        var ellHole = _part.Curves.CreateEllipse(
            new Point3d(cx, cy, 0.0),
            new Vector3d(1.0, 0.0, 0.0), new Vector3d(0.0, 1.0, 0.0),
            rHole, rHole, 0.0, 2.0 * Math.PI);
        sk1.AddGeometry(ellHole, Sketch.InferConstraintsOption.InferNoConstraints);
        try { sk1.Deactivate(Sketch.ViewReorient.True, Sketch.UpdateLevel.Model); } catch { }
        ExtrudeSketchCore(sk1, startOff, startOff + holeDepth,
            BooleanOperation.BooleanType.Subtract, body);

        // 2) conical countersink (cone, large top dia -> small bottom dia, subtract)
        NXOpen.Point axisPt = _part.Points.CreatePoint(new Point3d(cx, cy, startOff));
        NXOpen.Direction axisDir = _part.Directions.CreateDirection(
            new Point3d(cx, cy, startOff), new Vector3d(0.0, 0.0, 1.0),
            SmartObject.UpdateOption.WithinModeling);
        Axis coneAxis = _part.Axes.CreateAxis(axisPt, axisDir, SmartObject.UpdateOption.WithinModeling);

        var cb = _part.Features.CreateConeBuilder(null);
        try
        {
            cb.Type = NXOpen.Features.ConeBuilder.Types.DiametersAndHeight;
            cb.Axis = coneAxis;
            cb.BaseDiameter.RightHandSide = csDia.ToString("0.###", CultureInfo.InvariantCulture);
            cb.TopDiameter.RightHandSide = holeDia.ToString("0.###", CultureInfo.InvariantCulture);
            cb.Height.RightHandSide = csDepth.ToString("0.###", CultureInfo.InvariantCulture);
            cb.BooleanOption.Type = BooleanOperation.BooleanType.Subtract;
            cb.BooleanOption.SetTargetBodies(new Body[] { body });
            cb.CommitFeature();
        }
        catch (Exception e)
        {
            try { cb.Destroy(); } catch { }
            return ErrJson("countersink cone failed: " + e.Message);
        }
        cb.Destroy();

        return OkJson("countersink hole d=" + holeDia + " depth=" + holeDepth
            + " cs_d=" + csDia + " angle=" + csAngle + " depth=" + csDepth.ToString("0.###")
            + " at " + cx + "," + cy);
    }

    private static string Shell(string[] parts)
    {
        if (parts.Length < 4)
            return ErrJson("usage: nx_shell <body_id> <thickness> <remove_face_index> [inward=1]");
        Body body = GetBody(parts[1]);
        double thickness = D(parts[2]);
        int removeIdx;
        if (!int.TryParse(parts[3], out removeIdx))
            return ErrJson("remove_face_index must be an integer");
        bool inward = parts.Length < 5 || parts[4] != "0";

        if (double.IsNaN(thickness) || double.IsInfinity(thickness) || thickness <= 0)
            return ErrJson("thickness must be > 0");
        Face[] faces = body.GetFaces();
        if (removeIdx < 0 || removeIdx >= faces.Length)
            return ErrJson("remove_face_index out of range (0.." + (faces.Length - 1) + ")");

        var coll = _part.ScCollectors.CreateCollector();
        var faceRule = _part.ScRuleFactory.CreateRuleFaceDumb(new Face[] { faces[removeIdx] });
        // [NX12 port] NX 12 ScCollector has no AddRules(). Use the functionally
        // equivalent ReplaceRules(rules, createRulesWoUpdate) instead.
        // ReplaceRules has existed since NX4.0.0, so it is safe on NX 12.
        coll.ReplaceRules(new SelectionIntentRule[] { faceRule }, false);

        var sb = _part.Features.CreateShellBuilder(null);
        try
        {
            sb.Body = body;
            sb.Tolerance = 0.0254;
            sb.DefaultThickness.RightHandSide = thickness.ToString("0.###", CultureInfo.InvariantCulture);
            sb.DefaultThicknessFlip = inward;
            sb.RemovedFacesCollector = coll;
            sb.CommitFeature();
        }
        catch (Exception e)
        {
            try { sb.Destroy(); } catch { }
            try { coll.Destroy(); } catch { }
            return ErrJson("shell failed: " + e.Message);
        }
        sb.Destroy();
        try { coll.Destroy(); } catch { }

        return OkJson("body_id", parts[1],
            "shell t=" + thickness + " face=" + removeIdx + " inward=" + inward);
    }

    private static string ListEdges(string[] parts)
    {
        if (parts.Length < 2) return ErrJson("usage: nx_list_edges <body_id>");
        Body body;
        try { body = GetBody(parts[1]); }
        catch
        {
            // open-part sessions do not repopulate _bodies; fall back to the
            // first solid body in the work part.
            Body[] all = _part.Bodies.ToArray();
            body = null;
            foreach (Body b in all) if (b.IsSolidBody) { body = b; break; }
            if (body == null && all.Length > 0) body = all[0];
            if (body == null) return ErrJson("no body in work part");
        }
        Edge[] edges = body.GetEdges();
        var sb = new StringBuilder();
        sb.Append("{\"ok\":true,\"body_id\":\"").Append(Esc(parts[1])).Append("\",\"edge_count\":").Append(edges.Length).Append(",\"edges\":[");
        for (int i = 0; i < edges.Length; i++)
        {
            Edge e = edges[i];
            if (i > 0) sb.Append(",");
            string ctype = "Other";
            try { ctype = e.SolidEdgeType.ToString(); } catch { }
            Point3d s = new Point3d(), en = new Point3d();
            try { e.GetVertices(out s, out en); } catch { }
            double mx = (s.X + en.X) / 2.0, my = (s.Y + en.Y) / 2.0, mz = (s.Z + en.Z) / 2.0;
            bool linear = (ctype == "Linear");
            // bbox: exact for linear edges (start/end min/max); for curves the
            // endpoint min/max is NOT the true bounding box, so return null
            // rather than misleading geometry.
            string bbMinStr = "null", bbMaxStr = "null";
            if (linear)
            {
                Point3d bbmin = new Point3d(
                    Math.Min(s.X, en.X), Math.Min(s.Y, en.Y), Math.Min(s.Z, en.Z));
                Point3d bbmax = new Point3d(
                    Math.Max(s.X, en.X), Math.Max(s.Y, en.Y), Math.Max(s.Z, en.Z));
                bbMinStr = "[" + F(bbmin.X) + "," + F(bbmin.Y) + "," + F(bbmin.Z) + "]";
                bbMaxStr = "[" + F(bbmax.X) + "," + F(bbmax.Y) + "," + F(bbmax.Z) + "]";
            }
            double length = 0.0;
            try { length = e.GetLength(); } catch { }
            // direction: only for linear edges
            string dir = "OTHER";
            try
            {
                if (ctype == "Linear")
                {
                    double dx = Math.Abs(en.X - s.X), dy = Math.Abs(en.Y - s.Y), dz = Math.Abs(en.Z - s.Z);
                    if (dx > 1e-6 && dy < 1e-6 && dz < 1e-6) dir = "X";
                    else if (dy > 1e-6 && dx < 1e-6 && dz < 1e-6) dir = "Y";
                    else if (dz > 1e-6 && dx < 1e-6 && dy < 1e-6) dir = "Z";
                }
            }
            catch { }
            int nAdj = 0;
            try { Face[] af = e.GetFaces(); nAdj = (af != null) ? af.Length : 0; } catch { }
            string tagStr = "0";
            try { tagStr = e.Tag.ToString(); } catch { }
            sb.Append("{\"index\":").Append(i)
              .Append(",\"tag\":").Append(tagStr)
              .Append(",\"curve_type\":\"").Append(ctype).Append("\"")
              .Append(",\"start\":[").Append(F(s.X)).Append(",").Append(F(s.Y)).Append(",").Append(F(s.Z)).Append("]")
              .Append(",\"end\":[").Append(F(en.X)).Append(",").Append(F(en.Y)).Append(",").Append(F(en.Z)).Append("]")
              .Append(",\"midpoint\":[").Append(F(mx)).Append(",").Append(F(my)).Append(",").Append(F(mz)).Append("]")
              .Append(",\"length\":").Append(F(length))
              .Append(",\"bbox_min\":").Append(bbMinStr)
              .Append(",\"bbox_max\":").Append(bbMaxStr)
              .Append(",\"direction\":\"").Append(dir).Append("\"")
              .Append(",\"adjacent_faces\":").Append(nAdj)
              .Append("}");
        }
        sb.Append("]}");
        return sb.ToString();
    }

    private static string ListFaces(string[] parts)
    {
        if (parts.Length < 2) return ErrJson("usage: nx_list_faces <body_id>");
        Body body;
        try { body = GetBody(parts[1]); }
        catch
        {
            Body[] all = _part.Bodies.ToArray();
            body = null;
            foreach (Body b in all) if (b.IsSolidBody) { body = b; break; }
            if (body == null && all.Length > 0) body = all[0];
            if (body == null) return ErrJson("no body in work part");
        }
        Face[] faces = body.GetFaces();
        NXOpen.UF.UFSession ufL = NXOpen.UF.UFSession.GetUFSession();
        var sb = new StringBuilder();
        sb.Append("{\"ok\":true,\"body_id\":\"").Append(Esc(parts[1])).Append("\",\"face_count\":").Append(faces.Length).Append(",\"faces\":[");
        for (int i = 0; i < faces.Length; i++)
        {
            Face fc = faces[i];
            if (i > 0) sb.Append(",");
            string ftype = "Other";
            try { ftype = fc.SolidFaceType.ToString(); } catch { }
            string tagStr = "0";
            try { tagStr = fc.Tag.ToString(); } catch { }
            double area = 0.0;
            Point3d cent = new Point3d();
            Point3d normalP = new Point3d();
            bool planar = (ftype == "Planar");
            string faceErr = "";
            bool measured = false;
            try
            {
                var measProp = _session.GetType().GetProperty("Measurement",
                    System.Reflection.BindingFlags.Public | System.Reflection.BindingFlags.Instance);
                object meas = (measProp != null) ? measProp.GetValue(_session, null) : null;
                if (meas != null)
                {
                    var measType = meas.GetType();
                    var mGetFP = measType.GetMethod("GetFaceProperties");
                    if (mGetFP != null)
                    {
                        var par = mGetFP.GetParameters();
                    object alt = 0;
                    foreach (var pp in par)
                    {
                        if (pp.IsOut) continue;
                        if (pp.ParameterType.IsEnum) alt = System.Enum.Parse(pp.ParameterType, "Radius");
                    }
                    object[] margs = new object[] {
                        new ISurface[] { fc },
                        0.0,
                        alt,
                        false,
                        0.0, 0.0, null, new Point3d(), 0.0, 0.0, new Point3d(), false
                    };
                    mGetFP.Invoke(meas, margs);
                    area = (double)margs[4];
                    cent = (Point3d)margs[7];
                    measured = true;
                    }
                }
            }
            catch (System.Exception ex) { faceErr = ex.Message; }
            if (!measured)
            {
                area = 0.0; cent = new Point3d();
            }
            // normal for planar
            if (planar)
            {
                var t = fc.GetType();
                var surfProp = t.GetProperty("Surface");
                object surf = (surfProp != null) ? surfProp.GetValue(fc, null) : null;
                if (surf == null)
                {
                    var mGetSurf = t.GetMethod("GetSurface", new System.Type[0]);
                    if (mGetSurf != null) surf = mGetSurf.Invoke(fc, null);
                }
                if (surf is NXOpen.Plane)
                {
                    NXOpen.Vector3d nv = ((NXOpen.Plane)surf).Normal;
                    normalP = new Point3d(nv.X, nv.Y, nv.Z);
                }
            }
            string normalStr = "null";
            if (planar && (normalP.X != 0 || normalP.Y != 0 || normalP.Z != 0))
            {
                normalStr = "[" + F(normalP.X) + "," + F(normalP.Y) + "," + F(normalP.Z) + "]";
            }
            int nAdj = 0;
            try { Edge[] ed = fc.GetEdges(); nAdj = (ed != null) ? ed.Length : 0; } catch { }
            // UF enrichment: type code + center normal for ALL face types.
            // AskFaceData yields zeros for B-surfaces (this project's own
            // extrude walls are type 20/22), so sample AskFaceProps at the
            // uv-range center - the ListHoles route. One bad face must not
            // kill the whole listing: every failure degrades to null.
            int ufType = 0;
            try
            {
                double[] fPoint = new double[3];
                double[] fDir = new double[3];
                double[] fBox = new double[6];
                double fRad = 0.0, fRadData = 0.0;
                int fNorm = 0;
                ufL.Modl.AskFaceData(fc.Tag, out ufType, fPoint, fDir, fBox,
                    out fRad, out fRadData, out fNorm);
            }
            catch { }
            string dirStr = "null";
            try
            {
                double[] mm = new double[4];
                ufL.Modl.AskFaceUvMinmax(fc.Tag, mm);
                double u0 = mm[0], umax = mm[1], v0 = mm[2], vmax = mm[3];
                if (umax > u0 && vmax > v0)
                {
                    double[] cpt = new double[3];
                    double[] cnm = new double[3];
                    double[] crr = new double[2];
                    if (FacePropsAt(ufL, fc.Tag,
                        u0 + 0.5 * (umax - u0), v0 + 0.5 * (vmax - v0), cpt, cnm, crr))
                        dirStr = "[" + F(cnm[0]) + "," + F(cnm[1]) + "," + F(cnm[2]) + "]";
                }
            }
            catch { }
            sb.Append("{\"index\":").Append(i)
              .Append(",\"tag\":").Append(tagStr)
              .Append(",\"face_type\":\"").Append(ftype).Append("\"")
              .Append(",\"uf_type\":").Append(ufType)
              .Append(",\"centroid\":[").Append(F(cent.X)).Append(",").Append(F(cent.Y)).Append(",").Append(F(cent.Z)).Append("]")
              .Append(",\"area\":").Append(F(area))
              .Append(",\"normal\":").Append(normalStr)
              .Append(",\"dir\":").Append(dirStr)
              .Append(",\"adjacent_edges\":").Append(nAdj)
              .Append(",\"err\":\"").Append(Esc(faceErr)).Append("\"")
              .Append("}");
        }
        sb.Append("]}");
        return sb.ToString();
    }

    private static string F(double v)
    {
        return v.ToString("0.###", CultureInfo.InvariantCulture);
    }

    // nx_list_holes [body_id]
    // Model-side hole scan for process hole tables (钻孔工序/孔位明细). Classifies
    // cylindrical walls as hole vs boss and reports dia/depth/axis position.
    // Works on BOTH analytic cylinder faces (UF type 16) and the parametric
    // swept walls this project's sketch-extrude booleans produce - probed
    // 2026-11-06: nx_hole walls come back UF type 20 (managed "Swept"), plate
    // walls type 22 - via one uniform sampling route, because AskFaceData
    // yields zeros for non-analytic representations:
    //   1. sample AskFaceProps on a 3u x 2v grid: cylinder <=> every sample
    //      has one common finite principal radius R and one ~infinite one
    //      (probed: plane reports BOTH as NX's infinite constant ~3.94e8 mm,
    //      sphere/torus have both finite -> excluded; cone: R varies)
    //   2. axis direction = cross of the two most separated normals; the
    //      global +/- sign of the axis point P +/- R*n is fixed by checking
    //      which sign makes the per-sample axis candidates collinear
    //   3. depth = axial extent from param-span probes (exact for partial
    //      walls and any orientation); angular walk over the ~0-axial-span
    //      param gives full_wall (theta >= 6.0 rad)
    //   4. kind = UF_MODL_ask_point_containment at the axis mid-point
    //      (1 = inside solid -> boss, 2 = outside solid -> hole)
    // x/y/z is the axis point at the bbox mid-height (so a blind hole reads
    // z = start + depth/2); coordinates are model space (mm). Draft-angle
    // walls below the 1% radius-consistency tolerance read as cylinders with
    // the mean radius; cones/drill points, fillets and spheres are excluded
    // by the same test. Read-only companion of nx_export_hole_table_csv.
    private static string ListHoles(string[] parts)
    {
        if (_part == null) return ErrJson("no active part");
        Body body = null;
        string bidUsed = parts.Length > 1 ? parts[1] : "";
        if (bidUsed.Length > 0)
        {
            try { body = GetBody(bidUsed); }
            catch (Exception e) { return ErrJson("no body: " + e.Message); }
        }
        else
        {
            // Fall back to the first solid body that actually has faces:
            // the Bodies collection keeps CONSUMED boolean tool bodies
            // (GetFaces() = 0) after nx_unite, and landing on one would
            // report an empty scan (probed 2026-11-06).
            foreach (Body b in _part.Bodies.ToArray())
            {
                if (!b.IsSolidBody) continue;
                try { if (b.GetFaces().Length > 0) { body = b; break; } }
                catch { }
            }
            if (body == null) return ErrJson("no body with faces in work part");
        }
        // Echo the body that was ACTUALLY scanned (shift 36): with no
        // body_id argument the fallback above picks a body silently and the
        // response used to carry the empty input back - the caller could not
        // build BODY_n:f<i> face addresses from the rows (nx_mark_holes_op
        // needs them). Resolve the registered id by tag first; an
        // unregistered body falls back to its name so the caller can tell.
        if (bidUsed.Length == 0)
        {
            foreach (KeyValuePair<string, Body> kv in _bodies)
            {
                if (kv.Value.Tag.Equals(body.Tag)) { bidUsed = kv.Key; break; }
            }
            if (bidUsed.Length == 0)
            {
                try { bidUsed = body.Name ?? ""; } catch { }
            }
        }
        NXOpen.UF.UFSession uf = NXOpen.UF.UFSession.GetUFSession();
        Face[] faces = body.GetFaces();
        var rows = new StringBuilder();
        var skipped = new SortedDictionary<int, int>();
        int nHole = 0, nBoss = 0, nUnknown = 0, nCyl = 0;
        for (int i = 0; i < faces.Length; i++)
        {
            Face fc = faces[i];
            Tag fTag = fc.Tag;
            int ftype = 0;
            double[] fPoint = new double[3];
            double[] fDir = new double[3];
            double[] fBox = new double[6];
            double fRad = 0.0, fRadData = 0.0;
            int fNorm = 0;
            try
            {
                uf.Modl.AskFaceData(fTag, out ftype, fPoint, fDir, fBox,
                    out fRad, out fRadData, out fNorm);
            }
            catch (Exception ex)
            {
                if (!skipped.ContainsKey(-1)) skipped[-1] = 0;
                skipped[-1] = skipped[-1] + 1;
                Log("list_holes face " + i + " AskFaceData failed: " + ex.Message);
                continue;
            }

            double R = 0.0, depth = 0.0, theta = 0.0;
            double[] axisPt = new double[3];
            double[] axisDir = new double[3];
            // spheres (18) and tori/blend rings (19) are not hole walls;
            // excluding them upfront kills the hole-rim fillet false positive
            if (ftype == 18 || ftype == 19)
            {
                if (!skipped.ContainsKey(ftype)) skipped[ftype] = 0;
                skipped[ftype] = skipped[ftype] + 1;
                continue;
            }
            string fitErr = FitCylinder(uf, fTag, fBox,
                ref R, axisPt, axisDir, ref depth, ref theta);
            if (fitErr.Length > 0)
            {
                if (!skipped.ContainsKey(ftype)) skipped[ftype] = 0;
                skipped[ftype] = skipped[ftype] + 1;
                Log("list_holes face " + i + " ufType=" + ftype + " rejected: " + fitErr);
                continue;
            }
            nCyl++;

            // axis point at the bbox mid-height (axial projection of the
            // bbox centre onto the axis)
            double tMid = ((0.5 * (fBox[0] + fBox[3]) - axisPt[0]) * axisDir[0])
                 + ((0.5 * (fBox[1] + fBox[4]) - axisPt[1]) * axisDir[1])
                 + ((0.5 * (fBox[2] + fBox[5]) - axisPt[2]) * axisDir[2]);
            double[] aMid = new double[3] {
                axisPt[0] + tMid * axisDir[0],
                axisPt[1] + tMid * axisDir[1],
                axisPt[2] + tMid * axisDir[2] };

            string err = "";
            string kind = "unknown";
            int resp = 0;
            try
            {
                double[] probe = new double[3] { aMid[0], aMid[1], aMid[2] };
                uf.Modl.AskPointContainment(probe, body.Tag, out resp);
            }
            catch (Exception ec) { err = "containment: " + ec.Message; }
            // UF_MODL_ask_point_containment: 1 = inside, 2 = outside, 3 = on
            if (resp == 1) kind = "boss";
            else if (resp == 2) kind = "hole";
            if (kind == "hole") nHole++;
            else if (kind == "boss") nBoss++;
            else nUnknown++;

            bool fullWall = theta >= 6.0;
            double area = theta * R * depth;    // arc length x height, exact
            // op= hole-face tag (shift 33, 2026-11-17): nx_set_attribute OP <n>
            // face=BODY_n:f<i> stamps the operation on the hole wall;
            // nx_export_hole_table_csv group_by=op groups the drill sheet by
            // it. Read via GetUserAttributes (the typed GetStringUserAttribute
            // throws when the title is absent); only the canonical "OP" title
            // matches - no Chinese alias here, the loader compiles on the ANSI
            // code page (see nx_create_gdt_frame). '|' sanitized away like the
            // dimension route (keeps the CSV column discipline uniform).
            string opTxt = "";
            try
            {
                foreach (NXOpen.NXObject.AttributeInformation a in fc.GetUserAttributes())
                {
                    string at = "";
                    try { at = a.Title ?? ""; } catch { }
                    if (string.Equals(at, "OP", StringComparison.OrdinalIgnoreCase))
                    {
                        try { opTxt = a.StringValue ?? ""; } catch { }
                        break;
                    }
                }
            }
            catch { }
            opTxt = (opTxt ?? "").Trim().Replace('|', ' ');
            if (rows.Length > 0) rows.Append(",");
            rows.Append("{\"index\":").Append(nCyl - 1)
              .Append(",\"face_index\":").Append(i)
              .Append(",\"tag\":").Append(fTag.ToString())
              .Append(",\"kind\":\"").Append(kind).Append("\"")
              .Append(",\"uf_type\":").Append(ftype)
              .Append(",\"op\":\"").Append(Esc(opTxt)).Append("\"")
              .Append(",\"diameter\":").Append(F(2.0 * R))
              .Append(",\"radius\":").Append(F(R))
              .Append(",\"depth\":").Append(F(depth))
              .Append(",\"x\":").Append(F(aMid[0]))
              .Append(",\"y\":").Append(F(aMid[1]))
              .Append(",\"z\":").Append(F(aMid[2]))
              .Append(",\"area\":").Append(F(area))
              .Append(",\"sweep_rad\":").Append(F(theta))
              .Append(",\"full_wall\":").Append(fullWall ? "true" : "false")
              .Append(",\"containment\":").Append(resp)
              .Append(",\"axis_uf\":[").Append(F(fDir[0])).Append(",").Append(F(fDir[1]))
              .Append(",").Append(F(fDir[2])).Append("]")
              .Append(",\"point_uf\":[").Append(F(fPoint[0])).Append(",").Append(F(fPoint[1]))
              .Append(",").Append(F(fPoint[2])).Append("]")
              .Append(",\"err\":\"").Append(Esc(err)).Append("\"")
              .Append("}");
        }
        var sk = new StringBuilder();
        foreach (KeyValuePair<int, int> kv in skipped)
        {
            if (sk.Length > 0) sk.Append(",");
            sk.Append("\"").Append(kv.Key).Append("\":").Append(kv.Value);
        }
        string msg = "cylindrical faces=" + nCyl + " on " + faces.Length + " face(s);"
            + " hole=" + nHole + " boss=" + nBoss + " unknown=" + nUnknown;
        if (sk.Length > 0)
            msg += "; skipped non-cylinder by UF type: {" + sk.ToString() + "}";
        var sb = new StringBuilder();
        sb.Append("{\"ok\":true,\"body_id\":\"").Append(Esc(bidUsed))
          .Append("\",\"face_count\":").Append(faces.Length)
          .Append(",\"cylinder_count\":").Append(nCyl)
          .Append(",\"holes\":[").Append(rows.ToString()).Append("]")
          .Append(",\"skipped\":{").Append(sk.ToString()).Append("}")
          .Append(",\"result\":\"").Append(Esc(msg)).Append("\"}");
        return sb.ToString();
    }

    // nx_list_op_faces [body_id]
    // 工序简图数据源 (shift 35, 2026-11-18): scan registered bodies' faces for
    // the canonical "OP" attribute (stamped with
    // nx_set_attribute OP <n> face=BODY_n:f<i>, shift 33) and list the tagged
    // faces per body - the group key nx_export_op_images paints one palette
    // color per op and screenshots to a 工序简图 image; alone it answers
    // "which faces carry which operation" for review. Same attr scan as the
    // ListHoles op column (GetUserAttributes; the typed GetStringUserAttribute
    // throws when the title is absent; '|' sanitized away). Registered body
    // ids only (BODY_n from this session) - the paint route nx_set_color is
    // registered-ids-only too, so unregistered solid bodies with faces are
    // counted into the message as a hint to run nx_list_bodies first.
    // Read-only.
    private static string ListOpFaces(string[] parts)
    {
        if (_part == null) return ErrJson("no active part");
        string want = parts.Length > 1 ? parts[1].Trim() : "";
        var ids = new List<string>(_bodies.Keys);
        ids.Sort((a, b) =>
        {
            // BODY_<n> registration order - keep the list stable across scans
            int na = int.MaxValue, nb = int.MaxValue;
            string sa = a.StartsWith("BODY_", StringComparison.Ordinal) ? a.Substring(5) : a;
            string sbk = b.StartsWith("BODY_", StringComparison.Ordinal) ? b.Substring(5) : b;
            int.TryParse(sa, NumberStyles.Integer, CultureInfo.InvariantCulture, out na);
            int.TryParse(sbk, NumberStyles.Integer, CultureInfo.InvariantCulture, out nb);
            return na.CompareTo(nb);
        });
        var rows = new StringBuilder();
        var ops = new List<string>();
        var regTags = new HashSet<string>();
        foreach (Body b in _bodies.Values)
        {
            try { regTags.Add(b.Tag.ToString()); } catch { }
        }
        int count = 0, bodiesScanned = 0, unregistered = 0;
        bool wantFound = false;
        foreach (string bid in ids)
        {
            if (want.Length > 0 && bid != want) continue;
            wantFound = true;
            Body b = _bodies[bid];
            Face[] faces = null;
            try
            {
                if (!b.IsSolidBody) continue;
                faces = b.GetFaces();
            }
            catch { continue; }
            if (faces == null || faces.Length == 0) continue;
            bodiesScanned++;
            for (int i = 0; i < faces.Length; i++)
            {
                string opTxt = "";
                try
                {
                    foreach (NXOpen.NXObject.AttributeInformation a in faces[i].GetUserAttributes())
                    {
                        string at = "";
                        try { at = a.Title ?? ""; } catch { }
                        if (string.Equals(at, "OP", StringComparison.OrdinalIgnoreCase))
                        {
                            try { opTxt = a.StringValue ?? ""; } catch { }
                            break;
                        }
                    }
                }
                catch { }
                opTxt = (opTxt ?? "").Trim().Replace('|', ' ');
                if (opTxt.Length == 0) continue;
                if (!ops.Contains(opTxt)) ops.Add(opTxt);
                if (rows.Length > 0) rows.Append(",");
                rows.Append("{\"body_id\":\"").Append(Esc(bid))
                  .Append("\",\"face_index\":").Append(i)
                  .Append(",\"tag\":").Append(faces[i].Tag)
                  .Append(",\"op\":\"").Append(Esc(opTxt))
                  .Append("\"}");
                count++;
            }
        }
        if (want.Length > 0 && !wantFound)
            return ErrJson("unknown body id: " + want
                + " (not registered; run nx_list_bodies first)");
        // unregistered solid bodies with faces cannot be painted (the
        // nx_set_color route is registered-ids-only) - count them as a hint
        try
        {
            foreach (Body b in _part.Bodies.ToArray())
            {
                if (!b.IsSolidBody) continue;
                if (regTags.Contains(b.Tag.ToString())) continue;
                try { if (b.GetFaces().Length == 0) continue; } catch { continue; }
                unregistered++;
            }
        }
        catch { }
        string msg = "found " + count + " op-tagged face(s) on " + bodiesScanned
            + " registered body(ies), " + ops.Count + " distinct op value(s)";
        if (unregistered > 0)
            msg += "; " + unregistered
                + " solid body(ies) NOT registered (run nx_list_bodies to include them)";
        var head = new StringBuilder();
        head.Append("{\"ok\":true,\"count\":").Append(count)
          .Append(",\"bodies_scanned\":").Append(bodiesScanned)
          .Append(",\"unregistered\":").Append(unregistered)
          .Append(",\"op_values\":[");
        for (int i = 0; i < ops.Count; i++)
        {
            if (i > 0) head.Append(",");
            head.Append("\"").Append(Esc(ops[i])).Append("\"");
        }
        head.Append("],\"rows\":[").Append(rows.ToString()).Append("]")
          .Append(",\"result\":\"").Append(Esc(msg)).Append("\"}");
        return head.ToString();
    }

    // nx_list_body_bboxes [body_id]  (read-only, 2026-11-19 shift 44)
    // Per registered solid body: UF_MODL.AskBoundingBox extents, solid
    // volume, and every type-16 ANALYTIC cylinder face as {axis, point,
    // radius} (UF_MODL_ask_face_data: dir = cylinder axis, rad = radius).
    // This is the planning feed for nx_export_stock_list (下料规格/材料
    // 定额) - exposed separately from nx_create_stock so stock planning
    // runs WITHOUT creating the stock bodies (create_stock mutates the
    // model; planning must not). Registered-ids-only discipline (same as
    // nx_list_op_faces): unregistered solid bodies are counted into
    // "unregistered" with a hint, never silently planned.
    private static string ListBodyBoxes(string[] parts)
    {
        if (_part == null) return ErrJson("no active part");
        string want = parts.Length > 1 ? parts[1].Trim() : "";
        var ids = new List<string>(_bodies.Keys);
        ids.Sort((a, b) =>
        {
            // BODY_<n> registration order - keep the list stable across scans
            int na = int.MaxValue, nb = int.MaxValue;
            string sa = a.StartsWith("BODY_", StringComparison.Ordinal) ? a.Substring(5) : a;
            string sbk = b.StartsWith("BODY_", StringComparison.Ordinal) ? b.Substring(5) : b;
            int.TryParse(sa, NumberStyles.Integer, CultureInfo.InvariantCulture, out na);
            int.TryParse(sbk, NumberStyles.Integer, CultureInfo.InvariantCulture, out nb);
            return na.CompareTo(nb);
        });
        var regTags = new HashSet<string>();
        foreach (Body b in _bodies.Values)
        {
            try { regTags.Add(b.Tag.ToString()); } catch { }
        }
        NXOpen.UF.UFSession uf = NXOpen.UF.UFSession.GetUFSession();
        var rows = new StringBuilder();
        int count = 0, unregistered = 0;
        bool wantFound = false;
        foreach (string bid in ids)
        {
            if (want.Length > 0 && bid != want) continue;
            wantFound = true;
            Body b = _bodies[bid];
            try { if (!b.IsSolidBody) continue; } catch { continue; }
            double[] bb = new double[6];
            try { uf.Modl.AskBoundingBox(b.Tag, bb); }
            catch (Exception ex)
            {
                return ErrJson("list_body_bboxes: AskBoundingBox failed on "
                    + bid + ": " + ex.Message);
            }
            // analytic (type-16) cylinder faces -> axis / point / radius;
            // the stock planner covers coaxial-parallel cylinders from these
            var cyls = new StringBuilder();
            try
            {
                Face[] faces = b.GetFaces();
                foreach (Face f in faces)
                {
                    int ftype = 0;
                    double[] p = new double[3];
                    double[] dir = new double[3];
                    double[] box = new double[6];
                    double rad = 0.0, radData = 0.0;
                    int norm = 0;
                    uf.Modl.AskFaceData((Tag)(object)((int)f.Tag), out ftype,
                        p, dir, box, out rad, out radData, out norm);
                    if (ftype != 16) continue;
                    if (cyls.Length > 0) cyls.Append(",");
                    cyls.Append("{\"axis\":[").Append(F(dir[0])).Append(",")
                      .Append(F(dir[1])).Append(",").Append(F(dir[2]))
                      .Append("],\"point\":[").Append(F(p[0])).Append(",")
                      .Append(F(p[1])).Append(",").Append(F(p[2]))
                      .Append("],\"radius\":").Append(F(rad)).Append("}");
                }
            }
            catch { }
            double vol = SolidsVolume(new Body[] { b });
            if (rows.Length > 0) rows.Append(",");
            rows.Append("{\"id\":\"").Append(Esc(bid))
              .Append("\",\"tag\":").Append(b.Tag)
              .Append(",\"bbox_min\":[").Append(F(bb[0])).Append(",")
              .Append(F(bb[1])).Append(",").Append(F(bb[2])).Append("]")
              .Append(",\"bbox_max\":[").Append(F(bb[3])).Append(",")
              .Append(F(bb[4])).Append(",").Append(F(bb[5])).Append("]")
              .Append(",\"volume_mm3\":")
              .Append(vol.ToString("R", CultureInfo.InvariantCulture))
              .Append(",\"cylinders\":[").Append(cyls.ToString()).Append("]}");
            count++;
        }
        if (want.Length > 0 && !wantFound)
            return ErrJson("unknown body id: " + want
                + " (not registered; run nx_list_bodies first)");
        try
        {
            foreach (Body b in _part.Bodies.ToArray())
            {
                if (!b.IsSolidBody) continue;
                if (regTags.Contains(b.Tag.ToString())) continue;
                try { if (b.GetFaces().Length == 0) continue; } catch { continue; }
                unregistered++;
            }
        }
        catch { }
        string msg = "found " + count + " registered solid body(ies)"
            + (unregistered > 0
                ? "; " + unregistered + " solid body(ies) NOT registered "
                  + "(run nx_list_bodies to include them)"
                : "");
        return "{\"ok\":true,\"count\":" + count
          + ",\"unregistered\":" + unregistered
          + ",\"rows\":[" + rows.ToString() + "]"
          + ",\"result\":\"" + Esc(msg) + "\"}";
    }

    // nx_list_threads  (read-only, 2026-11-19 shift 45)
    // Model-side symbolic-thread scan for the machining list (螺纹加工清单):
    // EVERY feature of the work part goes through UF_MODL_ask_symb_thread_parms
    // (the raw 0x88 layout ProbeSymbAsk decodes, shift-42 ask-back route) - a
    // zero return means the feature IS a symbolic thread, anything else just
    // means "not a thread" and counts into features_scanned (never an error).
    // Rows carry the NX-stored raw strings (form/callout/major_dia/... - the
    // same slots the create probe echoes), the hand/starts flags and the host
    // cylinder face mapped into the registered-body nx_list_faces space
    // (BODY_n:f<i> addressing, ListHoles precedent), so the Python side can
    // join the thread-table row (tap drill / 杆径) on (form, callout) - shift-44
    // _load_thread_tables - and address the wall directly. Zero NX writes.
    private static string ListThreads(string[] parts)
    {
        if (_part == null) return ErrJson("no active part");
        if (_session == null) _session = Session.GetSession();
        // face tag -> {body_id, face_index} over REGISTERED solid bodies only
        // (registered-ids-only discipline, ListBodyBoxes precedent); a thread
        // on an unregistered host comes back with body_id="" / face_index=-1
        var faceMap = new Dictionary<string, object[]>();
        var ids = new List<string>(_bodies.Keys);
        ids.Sort((a, b) =>
        {
            // BODY_<n> numeric order - keep row order stable across scans
            int na = int.MaxValue, nb = int.MaxValue;
            string sa = a.StartsWith("BODY_", StringComparison.Ordinal) ? a.Substring(5) : a;
            string sbk = b.StartsWith("BODY_", StringComparison.Ordinal) ? b.Substring(5) : b;
            int.TryParse(sa, NumberStyles.Integer, CultureInfo.InvariantCulture, out na);
            int.TryParse(sbk, NumberStyles.Integer, CultureInfo.InvariantCulture, out nb);
            return na.CompareTo(nb);
        });
        foreach (string bid in ids)
        {
            Body b = _bodies[bid];
            try { if (!b.IsSolidBody) continue; } catch { continue; }
            Face[] faces;
            try { faces = b.GetFaces(); } catch { continue; }
            for (int i = 0; i < faces.Length; i++)
                faceMap[faces[i].Tag.ToString()] = new object[] { bid, i };
        }
        Feature[] feats;
        try { feats = _part.Features.ToArray(); }
        catch (Exception e) { return ErrJson("list_threads: " + e.Message); }
        var rows = new StringBuilder();
        int nThread = 0;
        foreach (Feature f in feats)
        {
            IntPtr askBuf = Marshal.AllocHGlobal(0x88);
            int rc;
            try
            {
                Marshal.Copy(new byte[0x88], 0, askBuf, 0x88);
                rc = UFAskSymbThreadRaw((int)(object)f.Tag, askBuf);
            }
            catch { Marshal.FreeHGlobal(askBuf); continue; }
            if (rc != 0) { Marshal.FreeHGlobal(askBuf); continue; }
            // decode BEFORE free - the strings are NX-allocated
            int cylFace = Marshal.ReadInt32(askBuf, 0x00);
            int startFace = Marshal.ReadInt32(askBuf, 0x04);
            double[] axis = new double[3];
            Marshal.Copy(askBuf + 8, axis, 0, 3);
            int includeInstances = Marshal.ReadInt32(askBuf, 0x20);
            int rotation = Marshal.ReadInt32(askBuf, 0x24);
            int lengthFlag = Marshal.ReadInt32(askBuf, 0x28);
            int tapered = Marshal.ReadInt32(askBuf, 0x2c);
            int numStarts = Marshal.ReadInt32(askBuf, 0x30);
            var sv = new string[9];
            for (int i = 0; i < 9; i++)
            {
                IntPtr p = Marshal.ReadIntPtr(askBuf, 0x38 + i * 8);
                sv[i] = (p == IntPtr.Zero) ? "" : Marshal.PtrToStringAnsi(p);
            }
            int internalFlag = Marshal.ReadInt32(askBuf, 0x80);
            UFFreeSymbThreadDataRaw(askBuf);
            Marshal.FreeHGlobal(askBuf);
            string bidOut = "";
            int faceIdx = -1;
            object[] hit;
            if (cylFace != 0 && faceMap.TryGetValue(cylFace.ToString(), out hit))
            {
                bidOut = (string)hit[0];
                faceIdx = (int)hit[1];
            }
            if (rows.Length > 0) rows.Append(",");
            rows.Append("{\"feature_name\":\"").Append(Esc(SafeFeatName(f)))
              .Append("\",\"feature_tag\":").Append((int)(object)f.Tag)
              .Append(",\"body_id\":\"").Append(Esc(bidOut))
              .Append("\",\"face_index\":").Append(faceIdx)
              .Append(",\"cyl_face\":").Append(cylFace)
              .Append(",\"start_face\":").Append(startFace)
              .Append(",\"axis\":[").Append(V3(axis[0])).Append(',')
              .Append(V3(axis[1])).Append(',').Append(V3(axis[2])).Append(']')
              .Append(",\"internal\":").Append(internalFlag)
              .Append(",\"length_flag\":").Append(lengthFlag)
              .Append(",\"tapered\":").Append(tapered)
              .Append(",\"num_starts\":").Append(numStarts)
              .Append(",\"include_instances\":").Append(includeInstances)
              .Append(",\"rotation\":").Append(rotation);
            for (int i = 0; i < 9; i++)
                rows.Append(",\"").Append(_SYMB_THREAD_SLOTS[i]).Append("\":\"")
                  .Append(Esc(sv[i])).Append('"');
            rows.Append('}');
            nThread++;
        }
        string msg = "scanned " + feats.Length + " feature(s), found "
            + nThread + " symbolic thread(s)";
        return "{\"ok\":true,\"features_scanned\":" + feats.Length
          + ",\"count\":" + nThread
          + ",\"rows\":[" + rows.ToString() + "]"
          + ",\"result\":\"" + Esc(msg) + "\"}";
    }

    // nx_list_assembly_stock  (read-only, 2026-11-19 shift 46)
    // Assembly-level stock planning feed (装配下料/材料定额数据源): one row
    // per DISTINCT prototype part in the component tree, qty from the full
    // walk (CountParts precedent), and per-solid-body bbox + volume +
    // type-16 analytic cylinders scanned in the PROTOTYPE's own space.
    // Blank sizing is intrinsic to the part - placement/rotation never
    // changes the blank - so prototype-space scan avoids every
    // occurrence-transform semantics question; the Python planner reuses
    // the shift-44 _stock_spec per body and multiplies by qty. Broken or
    // unloaded components yield rows with body_count=0 (honest, never
    // silently dropped); the assembly part's own bodies are NOT scanned
    // (assemblies rarely carry solids - nx_list_body_bboxes covers the
    // single-part case). Zero NX writes.
    private static void CollectStockProtos(NXOpen.Assemblies.Component comp,
        HashSet<string> seen, List<NXOpen.Part> order)
    {
        NXOpen.Assemblies.Component[] children = null;
        try { children = comp.GetChildren(); } catch { return; }
        if (children == null) return;
        foreach (NXOpen.Assemblies.Component child in children)
        {
            NXOpen.Part proto = null;
            try { proto = child.Prototype as NXOpen.Part; } catch { }
            if (proto != null)
            {
                string p = "";
                try { p = proto.FullPath; } catch { }
                if (p.Length > 0 && seen.Add(p)) order.Add(proto);
            }
            CollectStockProtos(child, seen, order);
        }
    }

    // SolidsVolume variant for a body owned by ANOTHER part: the measure
    // manager must come from the body's owning part (unit collection is
    // per-part), otherwise cross-part evaluation mis-units or throws.
    private static double SolidsVolumeFor(NXOpen.Part part, Body solid)
    {
        Unit massU = null, lenU = null, volU = null;
        try { massU = part.UnitCollection.FindObject("Kilogram"); } catch { }
        try { lenU = part.UnitCollection.FindObject("Millimeter"); } catch { }
        try { volU = part.UnitCollection.FindObject("CubicMillimeter"); } catch { }
        if (massU == null || lenU == null || volU == null) return double.NaN;
        try
        {
            return part.MeasureManager.NewMassProperties(
                new Unit[] { massU, lenU, volU }, 0.99,
                new Body[] { solid }).Volume;
        }
        catch
        {
            try
            {
                return part.MeasureManager.NewMassProperties(
                    new Unit[] { massU, lenU }, 0.99,
                    new Body[] { solid }).Volume;
            }
            catch { return double.NaN; }
        }
    }

    private static string ListAsmStock(string[] parts)
    {
        if (_part == null) return ErrJson("no active part");
        _session = Session.GetSession();
        NXOpen.Assemblies.Component root = null;
        try { root = _part.ComponentAssembly.RootComponent; } catch { }
        if (root == null)
            // ok=true with zero rows (nx_list_assembly precedent): the
            // typed NX_NO_ASSEMBLY error lives in the Python tool layer,
            // not in the loader (bridge ok=false collapses to
            // NX_LOADER_ERROR and the consumer loses the taxonomy)
            return "{\"ok\":true,\"count\":0,\"rows\":[],\"result\":\""
                + Esc("part has no components (not an assembly) - "
                    + "nx_list_body_bboxes covers single-part stock planning")
                + "\"}";
        var qty = new Dictionary<string, int>();
        CountParts(root, qty);
        var seen = new HashSet<string>();
        var order = new List<NXOpen.Part>();
        CollectStockProtos(root, seen, order);
        var uf = NXOpen.UF.UFSession.GetUFSession();
        var rows = new StringBuilder();
        int nRows = 0, nBodyTotal = 0, nNoBody = 0;
        foreach (NXOpen.Part proto in order)
        {
            string path = "";
            try { path = proto.FullPath; } catch { }
            int n = 0;
            qty.TryGetValue(path, out n);
            var bodies = new StringBuilder();
            int nBody = 0;
            try
            {
                foreach (Body b in proto.Bodies.ToArray())
                {
                    bool solid = false;
                    try { solid = b.IsSolidBody; } catch { }
                    if (!solid) continue;
                    try { if (b.GetFaces().Length == 0) continue; } catch { continue; }
                    double[] bb = new double[6];
                    try { uf.Modl.AskBoundingBox(b.Tag, bb); }
                    catch (Exception ex)
                    {
                        Log("list_asm_stock bbox on " + path + ": " + ex.Message);
                        continue;
                    }
                    var cyls = new StringBuilder();
                    try
                    {
                        foreach (Face f in b.GetFaces())
                        {
                            int ftype = 0;
                            double[] p = new double[3];
                            double[] dir = new double[3];
                            double[] box = new double[6];
                            double rad = 0.0, radData = 0.0;
                            int norm = 0;
                            uf.Modl.AskFaceData((Tag)(object)((int)f.Tag),
                                out ftype, p, dir, box, out rad, out radData,
                                out norm);
                            if (ftype != 16) continue;
                            if (cyls.Length > 0) cyls.Append(",");
                            cyls.Append("{\"axis\":[").Append(F(dir[0]))
                              .Append(",").Append(F(dir[1]))
                              .Append(",").Append(F(dir[2]))
                              .Append("],\"point\":[").Append(F(p[0]))
                              .Append(",").Append(F(p[1]))
                              .Append(",").Append(F(p[2]))
                              .Append("],\"radius\":").Append(F(rad)).Append("}");
                        }
                    }
                    catch { }
                    double vol = SolidsVolumeFor(proto, b);
                    if (bodies.Length > 0) bodies.Append(",");
                    bodies.Append("{\"bbox_min\":[").Append(F(bb[0]))
                      .Append(",").Append(F(bb[1])).Append(",").Append(F(bb[2]))
                      .Append("],\"bbox_max\":[").Append(F(bb[3]))
                      .Append(",").Append(F(bb[4])).Append(",").Append(F(bb[5]))
                      .Append("],\"volume_mm3\":")
                      .Append(vol.ToString("R", CultureInfo.InvariantCulture))
                      .Append(",\"cylinders\":[").Append(cyls.ToString())
                      .Append("]}");
                    nBody++;
                }
            }
            catch (Exception e)
            {
                Log("list_asm_stock bodies of " + path + ": " + e.Message);
            }
            if (nBody == 0) nNoBody++;
            nBodyTotal += nBody;
            string disp = "";
            try { disp = proto.Name ?? ""; } catch { }
            if (rows.Length > 0) rows.Append(",");
            rows.Append("{\"part\":\"").Append(Esc(path))
              .Append("\",\"name\":\"").Append(Esc(disp))
              .Append("\",\"qty\":").Append(n)
              .Append(",\"body_count\":").Append(nBody)
              .Append(",\"bodies\":[").Append(bodies.ToString()).Append("]")
              .Append(",\"attrs\":").Append(PartAttributesJson(proto))
              .Append("}");
            nRows++;
        }
        string msg = "planning feed: " + nRows + " distinct prototype part(s), "
            + nBodyTotal + " solid body(ies)"
            + (nNoBody > 0 ? "; " + nNoBody + " part(s) with NO solid body "
                + "(unloaded or featureless)" : "");
        return "{\"ok\":true,\"count\":" + nRows
          + ",\"rows\":[" + rows.ToString() + "]"
          + ",\"result\":\"" + Esc(msg) + "\"}";
    }

    // nx_refset_add_bodies [name=MODEL]
    // Create (or reuse) a named reference set in the work part and put every
    // solid body into it. Assembly components reference their child part's
    // refset (nx_add_component defaults to MODEL); a child part whose bodies
    // are in NO refset displays as an empty component - drafting views of the
    // assembly render blank and mass_properties sees no geometry (probed
    // 2026-11-06). Call this on the child part BEFORE nx_add_component, then
    // nx_save_part. The assembly-side load fix (EnsureChildLoaded /
    // prototype LoadFully in OpenPart) pulls the geometry in.
    private static string RefsetAddBodies(string[] parts)
    {
        if (_part == null) return ErrJson("no active part");
        string name = parts.Length > 1 && parts[1].Trim().Length > 0
            ? parts[1].Trim() : "MODEL";
        try
        {
            var bodies = new List<NXOpen.NXObject>();
            foreach (Body b in _part.Bodies.ToArray())
            {
                bool solid = false;
                try { solid = b.IsSolidBody; } catch { }
                if (solid) bodies.Add(b);
            }
            if (bodies.Count == 0) return ErrJson("no solid bodies in work part");
            NXOpen.ReferenceSet rs = null;
            try { rs = _part.FindObject(name) as NXOpen.ReferenceSet; } catch { }
            if (rs == null)
            {
                rs = _part.CreateReferenceSet();
                try { rs.SetName(name); } catch { }
                rs.AddObjectsToReferenceSet(bodies.ToArray());
                return OkJson("refset", name,
                    "refset " + name + " created with " + bodies.Count
                    + " solid body(ies)");
            }
            rs.AddObjectsToReferenceSet(bodies.ToArray());
            int members = 0;
            try { members = rs.AskMembersInReferenceSet().Length; } catch { }
            return OkJson("refset", name,
                "refset " + name + " reused; added " + bodies.Count
                + " solid body(ies), now " + members + " member(s)");
        }
        catch (Exception e)
        {
            return ErrJson("refset_add_bodies failed: " + e.Message);
        }
    }

    // ---- explosion views (爆炸视图, 装配工序卡配图) ---------------------------
    //
    // An explosion is a named view state of the assembly: each component can
    // carry a translation (UF_ASSEM_explode_component, 4x4 COLUMN-vector
    // transform - translation in the 4th column, per uf_assem.h "Component
    // Transform" section). Attach it to a drafting view with
    // nx_create_projected_view ... explosion=<name>
    // (UF_ASSEM_set_view_explosion) so the sheet renders the exploded state;
    // export the PDF for the process card as usual.
    private static NXOpen.Assemblies.Explosion FindExplosion(string name)
    {
        if (_part == null) throw new Exception("no active part");
        NXOpen.Assemblies.Explosion e = null;
        try { e = _part.ComponentAssembly.Explosions.FindObject(name); } catch { }
        if (e == null)
        {
            foreach (NXOpen.Assemblies.Explosion x in _part.ComponentAssembly.Explosions.ToArray())
            {
                string nm = ""; try { nm = x.Name; } catch { }
                if (string.Equals(nm, name, StringComparison.OrdinalIgnoreCase)) { e = x; break; }
            }
        }
        if (e == null)
            throw new Exception("no explosion named " + name + " (create one with nx_create_explosion)");
        return e;
    }

    private static NXOpen.Assemblies.Component FindComponentByName(string target)
    {
        NXOpen.Assemblies.Component root = _part.ComponentAssembly.RootComponent;
        NXOpen.Assemblies.Component[] kids = null;
        try { kids = root.GetChildren(); }
        catch (Exception e) { throw new Exception("root.GetChildren failed: " + e.Message); }
        foreach (NXOpen.Assemblies.Component c in kids)
        {
            if (c == null) continue;   // broken/dangling component row
            string nm = ""; try { nm = c.Name; } catch { }
            string dn = ""; try { dn = c.DisplayName; } catch { }
            if (string.Equals(nm, target, StringComparison.OrdinalIgnoreCase)
                || string.Equals(dn, target, StringComparison.OrdinalIgnoreCase))
                return c;
        }
        var avail = new StringBuilder();
        foreach (NXOpen.Assemblies.Component c in kids)
        {
            if (c == null) { avail.Append(" <broken>"); continue; }
            string nm = ""; try { nm = c.DisplayName; } catch { }
            if (avail.Length > 0) avail.Append(", ");
            avail.Append(nm);
        }
        throw new Exception("no component named " + target + " (root children: " + avail.ToString() + ")");
    }

    // nx_create_explosion [name]
    private static string CreateExplosionCmd(string[] parts)
    {
        if (_part == null) return ErrJson("no active part");
        string name = parts.Length > 1 && parts[1].Trim().Length > 0
            ? parts[1].Trim() : ("EXPLOSION_" + (++_explosionCounter));
        try
        {
            NXOpen.Assemblies.Explosion e = _part.ComponentAssembly.Explosions.Create(name);
            Tag t = e.Tag;
            _explosions[name] = t;
            int nComp = 0;
            try { nComp = _part.ComponentAssembly.RootComponent.GetChildren().Length; } catch { }
            return OkJson("explosion", name,
                "explosion " + name + " created (root components=" + nComp + ")");
        }
        catch (Exception ex)
        {
            return ErrJson("create_explosion failed: " + ex.Message
                + " (the part must be an assembly; name must be unique)");
        }
    }

    // nx_explode_component <explosion_name> <component_name> <dx> <dy> <dz>
    private static string ExplodeComponentCmd(string[] parts)
    {
        if (parts.Length < 6)
            return ErrJson("usage: nx_explode_component <explosion_name> <component_name> <dx> <dy> <dz>");
        try
        {
            NXOpen.Assemblies.Explosion e = FindExplosion(parts[1]);
            NXOpen.Assemblies.Component comp = FindComponentByName(parts[2]);
            double dx = D(parts[3]), dy = D(parts[4]), dz = D(parts[5]);
            NXOpen.UF.UFSession uf = NXOpen.UF.UFSession.GetUFSession();
            double[,] m = new double[4, 4];
            m[0, 0] = 1.0; m[1, 1] = 1.0; m[2, 2] = 1.0; m[3, 3] = 1.0;
            m[0, 3] = dx; m[1, 3] = dy; m[2, 3] = dz;
            uf.Assem.ExplodeComponent(e.Tag, comp.Tag, m);
            // echo back what NX stored - catches any row/column convention
            // mismatch immediately instead of at PDF time
            NXOpen.UF.UFAssem.ExplStatus st = NXOpen.UF.UFAssem.ExplStatus.Unexploded;
            double[,] echo = new double[4, 4];
            string echoErr = "";
            try { uf.Assem.AskCompExplosion(e.Tag, comp.Tag, out st, echo); }
            catch (Exception ec) { echoErr = ec.Message; }
            string msg = "component " + parts[2] + " exploded by (" + F(dx) + "," + F(dy) + "," + F(dz) + ")"
                + " status=" + st;
            if (echoErr.Length > 0) msg += "; ask_comp_explosion: " + echoErr;
            else msg += "; stored translation=(" + F(echo[0, 3]) + "," + F(echo[1, 3]) + "," + F(echo[2, 3]) + ")";
            return OkJson("component", parts[2], msg);
        }
        catch (Exception ex)
        {
            return ErrJson("explode_component failed: " + ex.Message);
        }
    }

    // nx_unexplode_component <explosion_name> <component_name>
    private static string UnexplodeComponentCmd(string[] parts)
    {
        if (parts.Length < 3)
            return ErrJson("usage: nx_unexplode_component <explosion_name> <component_name>");
        try
        {
            NXOpen.Assemblies.Explosion e = FindExplosion(parts[1]);
            NXOpen.Assemblies.Component comp = FindComponentByName(parts[2]);
            NXOpen.UF.UFSession uf = NXOpen.UF.UFSession.GetUFSession();
            uf.Assem.UnexplodeComponent(e.Tag, comp.Tag);
            return OkJson("component", parts[2], "component " + parts[2] + " unexploded");
        }
        catch (Exception ex)
        {
            return ErrJson("unexplode_component failed: " + ex.Message);
        }
    }

    // nx_list_explosions
    private static string ListExplosionsCmd()
    {
        if (_part == null) return ErrJson("no active part");
        try
        {
            var sb = new StringBuilder();
            int n = 0;
            foreach (NXOpen.Assemblies.Explosion x in _part.ComponentAssembly.Explosions.ToArray())
            {
                string nm = ""; try { nm = x.Name; } catch { }
                Tag t = x.Tag;
                if (sb.Length > 0) sb.Append(",");
                sb.Append("{\"name\":\"").Append(Esc(nm))
                  .Append("\",\"tag\":").Append(t.ToString()).Append("}");
                n++;
            }
            var sb2 = new StringBuilder();
            sb2.Append("{\"ok\":true,\"count\":").Append(n)
               .Append(",\"explosions\":[").Append(sb.ToString()).Append("]")
               .Append(",\"result\":\"").Append(Esc("found " + n + " explosion(s)")).Append("\"}");
            return sb2.ToString();
        }
        catch (Exception ex)
        {
            return ErrJson("list_explosions failed: " + ex.Message);
        }
    }

    // nx_probe_face <body_id> <face_index>
    // Raw UF evaluator dump for diagnosing face parametrization semantics    // (uv bounds order, AskFaceProps outputs at (0,0) and (1,1)). Temporary
    // diagnostic helper for the nx_list_holes cylinder fit.
    // ---- selection reflux + face provenance --------------------------------
    // made_by idea borrowed from text-to-cad's inspection layer: every face
    // answers "which feature produced it", so a picked/listed face maps back
    // to the modeling step that owns it. Facts only: owner lists keep count
    // and errors visible; post-unite bodies may report zero owners (known NX
    // unite limitation, see 受阻项调研档案).
    private static string OwnersJson(Face face, out int count, out string err)
    {
        var sb = new StringBuilder();
        count = 0;
        err = "";
        try
        {
            foreach (Feature feat in _part.Features.ToArray())
            {
                Face[] ff = null;
                // Feature.GetFaces() is not in the NX12 managed API surface;
                // discover it (then GetEntities) by reflection at run time.
                try
                {
                    var mi = feat.GetType().GetMethod("GetFaces", new System.Type[0]);
                    if (mi != null) ff = mi.Invoke(feat, null) as Face[];
                }
                catch { ff = null; }
                if (ff == null)
                {
                    try
                    {
                        var mi = feat.GetType().GetMethod("GetEntities", new System.Type[0]);
                        object[] ents = (mi != null) ? mi.Invoke(feat, null) as object[] : null;
                        if (ents != null && ents.Length > 0)
                        {
                            var faces = new System.Collections.Generic.List<Face>();
                            foreach (object e in ents)
                            {
                                var f = e as Face;
                                if (f != null) faces.Add(f);
                            }
                            ff = faces.ToArray();
                        }
                    }
                    catch { ff = null; }
                }
                if (ff == null || ff.Length == 0) continue;
                bool hit = false;
                foreach (Face f in ff) { if (f.Tag == face.Tag) { hit = true; break; } }
                if (!hit) continue;
                string fname = "", ftype = "";
                try { fname = feat.Name ?? ""; } catch { }
                // Feature.Name is frequently empty/localized (经验总结档案 特征名
                // 本地化坑) - fall back to JournalIdentifier, the same stable
                // "EXTRUDE(1)" convention nx_list_bodies reports.
                if (fname.Length == 0)
                {
                    try { fname = feat.JournalIdentifier ?? ""; } catch { }
                }
                try { ftype = feat.FeatureType ?? ""; } catch { }
                if (count > 0) sb.Append(",");
                sb.Append("{\"feature\":\"").Append(Esc(fname))
                  .Append("\",\"type\":\"").Append(Esc(ftype)).Append("\"}");
                count++;
            }
        }
        catch (Exception e) { err = e.Message; }
        return "[" + sb.ToString() + "]";
    }

    private static Body FindOwningBody(Face face)
    {
        try
        {
            Body[] all = _part.Bodies.ToArray();
            foreach (Body b in all)
            {
                try
                {
                    Face[] fs = b.GetFaces();
                    foreach (Face f in fs) { if (f.Tag == face.Tag) return b; }
                }
                catch { }
            }
        }
        catch { }
        return null;
    }

    private static int FaceIndexInBody(Body body, Face face)
    {
        if (body == null) return -1;
        try
        {
            Face[] fs = body.GetFaces();
            for (int i = 0; i < fs.Length; i++)
            {
                if (fs[i].Tag == face.Tag) return i;
            }
        }
        catch { }
        return -1;
    }

    private static int EdgeIndexInBody(Body body, Edge edge)
    {
        if (body == null) return -1;
        try
        {
            Edge[] es = body.GetEdges();
            for (int i = 0; i < es.Length; i++)
            {
                if (es[i].Tag == edge.Tag) return i;
            }
        }
        catch { }
        return -1;
    }

    // nx_face_provenance <body_id> <face_index>
    // face_index uses the SAME indexing as nx_list_faces (body.GetFaces()
    // order), so the agent can pair geometry facts (area/centroid) with
    // ownership facts without a second index space.
    private static string FaceProvenance(string[] parts)
    {
        if (parts.Length < 3) return ErrJson("usage: nx_face_provenance <body_id> <face_index>");
        if (_part == null) return ErrJson("no active part");
        Body body;
        try { body = GetBody(parts[1]); }
        catch (Exception e) { return ErrJson("body not found: " + e.Message); }
        Face[] faces;
        try { faces = body.GetFaces(); }
        catch (Exception e) { return ErrJson("GetFaces failed: " + e.Message); }
        int fi = (int)double.Parse(parts[2], CultureInfo.InvariantCulture);
        if (fi < 0 || fi >= faces.Length)
            return ErrJson("face index out of range 0.." + (faces.Length - 1));
        Face face = faces[fi];
        string ftype = "";
        try { ftype = face.SolidFaceType.ToString(); } catch { }
        int count = 0;
        string err = "";
        string owners = OwnersJson(face, out count, out err);
        var sb = new StringBuilder();
        sb.Append("{\"ok\":true,\"body_id\":\"").Append(Esc(parts[1]))
          .Append("\",\"face_index\":").Append(fi)
          .Append(",\"tag\":").Append(face.Tag)
          .Append(",\"face_type\":\"").Append(Esc(ftype)).Append("\"")
          .Append(",\"owner_count\":").Append(count)
          .Append(",\"made_by\":").Append(owners)
          .Append(",\"owner_err\":\"").Append(Esc(err)).Append("\"")
          .Append("}");
        return sb.ToString();
    }

    // nx_set_color <color> <body_id> [face=0,2,5] [all_faces=1] [reset=1]
    // Display-color control for process visualization: paint machined/clamped/
    // datum faces or whole bodies (加工面/夹持面着色，配 nx_screenshot 入工序卡；
    // 与 nx_face_provenance/nx_get_selection 组合：溯源/点选 → 着色).
    // <color> = NX color index (1..216) or color NAME resolved against the part
    // color table via UF_DISP.AskColor (case-insensitive first match, e.g. Red).
    // Body-level: UF Obj.SetColor on the body tag. Face-level: per-face
    // UF Obj.SetColor (Face is NOT a DisplayableObject - no Face.Color in
    // .NET). reset=1 paints faces back to the body's CURRENT color ("inherit";
    // UF has no color unset) and ignores <color>. Every target echoes
    // before/after read back via UF Obj.AskDisplayProperties so a silent
    // no-op cannot masquerade as success (别只信 created, 经验总结档案).
    private static string SetColor(string[] parts)
    {
        if (parts.Length < 3)
            return ErrJson("usage: nx_set_color <color> <body_id> [face=0,2,5] [all_faces=1] [reset=1]");
        if (_part == null) return ErrJson("no active part");
        try
        {
            NXOpen.UF.UFSession uf = NXOpen.UF.UFSession.GetUFSession();

            // resolve <color>: index, or name via the NX color table
            string cspec = parts[1].Trim();
            int color = 0;
            string colorName = "";
            double[] colorRgb = null;
            int parsed;
            if (int.TryParse(cspec, NumberStyles.Integer, CultureInfo.InvariantCulture, out parsed))
            {
                if (parsed < 1 || parsed > 216)
                    return ErrJson("color index out of range 1..216: " + cspec);
                color = parsed;
            }
            else
            {
                // zh NX builds localize only the core palette (红色/蓝色/...),
                // the rest keep English names; callers may pass multiple
                // candidates separated by '|' (Python side appends the alias).
                int count = 0;
                try { uf.Disp.AskColorCount(out count); } catch { }
                if (count <= 0 || count > 1000) count = 216;
                string[] candidates = cspec.Split('|');
                double[] rgb = new double[3];
                foreach (string cand in candidates)
                {
                    string want = cand.Trim().ToLowerInvariant();
                    if (want.Length == 0) continue;
                    for (int i = 1; i <= count; i++)
                    {
                        string nm = null;
                        try { uf.Disp.AskColor(i, 0, out nm, rgb); }
                        catch { continue; }
                        if (!string.IsNullOrEmpty(nm)
                            && nm.Trim().ToLowerInvariant() == want)
                        {
                            color = i;
                            colorName = nm.Trim();
                            colorRgb = new double[] { rgb[0], rgb[1], rgb[2] };
                            break;
                        }
                    }
                    if (color > 0) break;
                }
                if (color <= 0)
                    return ErrJson("color name not found in NX color table: " + cspec);
            }
            if (colorRgb == null || string.IsNullOrEmpty(colorName))
            {
                try
                {
                    string nm = null;
                    double[] rgb = new double[3];
                    uf.Disp.AskColor(color, 0, out nm, rgb);
                    colorName = string.IsNullOrEmpty(nm) ? "" : nm.Trim();
                    colorRgb = new double[] { rgb[0], rgb[1], rgb[2] };
                }
                catch { }
            }

            Body body;
            // write tool: no silent fallback - GetBody's "first solid body"
            // convention must not recolor the WRONG body on a typo'd id.
            // Registered ids only (nx_list_bodies/nx_extrude populate them);
            // message tells the caller how to fix it.
            if (!_bodies.TryGetValue(parts[2], out body))
                return ErrJson("unknown body id: " + parts[2]
                    + " (not registered; run nx_list_bodies first)");

            // parse options
            List<int> faceIdx = new List<int>();
            bool allFaces = false, reset = false;
            for (int i = 3; i < parts.Length; i++)
            {
                string p = parts[i];
                int eq = p.IndexOf('=');
                if (eq <= 0) return ErrJson("bad option: " + p);
                string key = p.Substring(0, eq).Trim().ToLowerInvariant();
                string val = p.Substring(eq + 1).Trim();
                if (key == "face")
                {
                    foreach (int fi in ParseIndices(val)) faceIdx.Add(fi);
                }
                else if (key == "all_faces") { allFaces = val == "1"; }
                else if (key == "reset") { reset = val == "1"; }
                else return ErrJson("unknown option: " + p);
            }

            Face[] faces = null;
            if (faceIdx.Count > 0 || allFaces || reset)
            {
                try { faces = body.GetFaces(); }
                catch (Exception e) { return ErrJson("GetFaces failed: " + e.Message); }
            }
            // reset without explicit targets inherits for ALL faces
            if (reset && faceIdx.Count == 0) allFaces = true;
            if (allFaces)
            {
                faceIdx = new List<int>();
                for (int i = 0; i < faces.Length; i++) faceIdx.Add(i);
            }
            if (faceIdx.Count > 256)
                return ErrJson("too many faces (" + faceIdx.Count + "); cap is 256 - split the call");

            // reset paints faces with the body's current color
            if (reset)
            {
                NXOpen.UF.UFObj.DispProps bp;
                uf.Obj.AskDisplayProperties(body.Tag, out bp);
                color = bp.color;
                if (color <= 0)
                    return ErrJson("body has no usable color for reset (read " + color + ")");
            }

            var sb = new StringBuilder();
            int changed = 0;
            // body-level apply only when no face targets were requested
            if (faces == null)
            {
                NXOpen.UF.UFObj.DispProps before, after;
                uf.Obj.AskDisplayProperties(body.Tag, out before);
                uf.Obj.SetColor(body.Tag, color);
                uf.Obj.AskDisplayProperties(body.Tag, out after);
                bool ok = after.color == color;
                if (ok) changed++;
                sb.Append("{\"kind\":\"body\",\"index\":-1,\"tag\":").Append(body.Tag)
                  .Append(",\"before\":").Append(before.color)
                  .Append(",\"after\":").Append(after.color)
                  .Append(",\"changed\":").Append(ok ? "true" : "false")
                  .Append("}");
            }
            else
            {
                bool first = true;
                // body current color kept in the echo for context
                NXOpen.UF.UFObj.DispProps bprops;
                uf.Obj.AskDisplayProperties(body.Tag, out bprops);
                sb.Append("{\"kind\":\"body\",\"index\":-1,\"tag\":").Append(body.Tag)
                  .Append(",\"before\":").Append(bprops.color)
                  .Append(",\"after\":").Append(bprops.color)
                  .Append(",\"changed\":false}");
                first = false;
                foreach (int fi in faceIdx)
                {
                    if (fi < 0 || fi >= faces.Length)
                        return ErrJson("face index out of range 0.."
                            + (faces.Length - 1) + ": " + fi);
                }
                foreach (int fi in faceIdx)
                {
                    Face f = faces[fi];
                    NXOpen.UF.UFObj.DispProps before;
                    uf.Obj.AskDisplayProperties(f.Tag, out before);
                    uf.Obj.SetColor(f.Tag, color);
                    NXOpen.UF.UFObj.DispProps after;
                    uf.Obj.AskDisplayProperties(f.Tag, out after);
                    bool ok = after.color == color;
                    if (ok) changed++;
                    if (!first) sb.Append(",");
                    first = false;
                    sb.Append("{\"kind\":\"face\",\"index\":").Append(fi)
                      .Append(",\"tag\":").Append(f.Tag)
                      .Append(",\"before\":").Append(before.color)
                      .Append(",\"after\":").Append(after.color)
                      .Append(",\"changed\":").Append(ok ? "true" : "false")
                      .Append("}");
                }
            }

            if (changed == 0)
                return ErrJson("no target changed color (read-back mismatch); "
                    + "targets: " + sb.ToString());

            var head = new StringBuilder();
            head.Append("{\"ok\":true,\"color\":").Append(color)
              .Append(",\"color_name\":\"").Append(Esc(colorName)).Append("\"");
            if (colorRgb != null)
                head.Append(",\"rgb\":[")
                  .Append(colorRgb[0].ToString("0.###", CultureInfo.InvariantCulture)).Append(",")
                  .Append(colorRgb[1].ToString("0.###", CultureInfo.InvariantCulture)).Append(",")
                  .Append(colorRgb[2].ToString("0.###", CultureInfo.InvariantCulture)).Append("]");
            head.Append(",\"body_id\":\"").Append(Esc(parts[2])).Append("\"")
              .Append(",\"mode\":\"").Append(reset ? "reset" : (faces == null ? "body" : "faces")).Append("\"")
              .Append(",\"count\":").Append(changed)
              .Append(",\"targets\":[").Append(sb.ToString()).Append("]")
              .Append("}");
            return head.ToString();
        }
        catch (Exception e)
        {
            return ErrJson("set_color failed: " + e.Message);
        }
    }

    // nx_set_layer <body_id|all> <layer>
    // Process layer management (毛坯层/成品层): move solid bodies to a layer
    // (1..256) so stock/finished visibility can be toggled per layer via
    // nx_set_layer_status. Targets: a registered body id (BODY_<n>, created
    // in-session) or the literal "all" = every solid body in the work part
    // (covers opened parts whose bodies were never registered). Write tool,
    // so no silent "first body" fallback on a typo'd id - same discipline as
    // nx_set_color. Route: UF Obj.SetLayerAllowHidden (plain UF_OBJ_set_layer
    // refuses hidden/blanked objects; this accepts both). Every target echoes
    // before/after via UF Obj.AskDisplayProperties (the same DispProps route
    // the nx_set_color color echo uses) - a move that did not take is an
    // error, not a success. The response also echoes the TARGET layer's
    // status: NX does not unblank on move, so "moved to hidden layer" carries
    // an explicit note instead of the body silently vanishing from view.
    private static string SetLayer(string[] parts)
    {
        if (parts.Length < 3)
            return ErrJson("usage: nx_set_layer <body_id|all> <layer>");
        if (_part == null) return ErrJson("no active part");
        try
        {
            NXOpen.UF.UFSession uf = NXOpen.UF.UFSession.GetUFSession();
            int layer;
            if (!int.TryParse(parts[2], NumberStyles.Integer, CultureInfo.InvariantCulture, out layer)
                || layer < 1 || layer > 256)
                return ErrJson("layer must be an integer 1..256: " + parts[2]);

            var targets = new List<Body>();
            var ids = new List<string>();
            bool all = parts[1].Trim().ToLowerInvariant() == "all";
            if (all)
            {
                foreach (Body b in _part.Bodies)
                {
                    if (!b.IsSolidBody) continue;
                    targets.Add(b);
                    string id = "";
                    foreach (var kv in _bodies) if (kv.Value.Tag == b.Tag) { id = kv.Key; break; }
                    ids.Add(id);
                }
                if (targets.Count == 0)
                    return ErrJson("no solid body in work part (nothing to move)");
            }
            else
            {
                string who = parts[1].Trim();
                Body body;
                if (!_bodies.TryGetValue(who, out body))
                    return ErrJson("unknown body id: " + who
                        + " (not registered; use a BODY_<n> id from this session or \"all\")");
                targets.Add(body);
                ids.Add(who);
            }

            var sb = new StringBuilder();
            int changed = 0;
            // target-layer status echo: moving to a HIDDEN layer makes the
            // bodies invisible (NX semantics - move does not unblank), so the
            // response names the state and the note says how to show it
            int tgtStatus = 2;
            try { uf.Layer.AskStatus(layer, out tgtStatus); } catch { }
            for (int i = 0; i < targets.Count; i++)
            {
                if (i > 0) sb.Append(",");
                NXOpen.UF.UFObj.DispProps before, after;
                uf.Obj.AskDisplayProperties(targets[i].Tag, out before);
                uf.Obj.SetLayerAllowHidden(targets[i].Tag, layer);
                uf.Obj.AskDisplayProperties(targets[i].Tag, out after);
                bool ok = after.layer == layer;
                if (ok) changed++;
                sb.Append("{\"body_id\":\"").Append(Esc(ids[i]))
                  .Append("\",\"name\":\"").Append(Esc(DisplayName(targets[i])))
                  .Append("\",\"tag\":").Append(targets[i].Tag)
                  .Append(",\"before\":").Append(before.layer)
                  .Append(",\"after\":").Append(after.layer)
                  .Append(",\"changed\":").Append(ok ? "true" : "false")
                  .Append("}");
            }
            if (changed == 0)
                return ErrJson("no target moved (read-back mismatch); targets: " + sb.ToString());
            string note = tgtStatus == 4
                ? "layer " + layer + " is hidden - bodies moved but INVISIBLE;"
                  + " nx_set_layer_status " + layer + " selectable to show them"
                : "";
            return "{\"ok\":true,\"layer\":" + layer
                + ",\"mode\":\"" + (all ? "all" : "body") + "\""
                + ",\"count\":" + changed
                + ",\"target_layer_status\":" + tgtStatus
                + ",\"target_layer_status_name\":\"" + LayerStatusName(tgtStatus) + "\""
                + ",\"note\":\"" + Esc(note) + "\""
                + ",\"targets\":[" + sb.ToString() + "]"
                + "}";
        }
        catch (Exception e)
        {
            return ErrJson("set_layer failed: " + e.Message);
        }
    }

    // nx_list_layers
    // Layer inventory for the 毛坯层/成品层 workflow: work layer, per-layer
    // status and solid-body bucketing. Status = the UF_LAYER status integers
    // (1=work 2=selectable(active) 3=reference(visible-only) 4=hidden(blank));
    // names are resolved here in English only (source compiles under ANSI) -
    // the bilingual display names live Python-side. Body layers read through
    // UF Obj.AskDisplayProperties, the same route the write tools echo with,
    // so list and set cannot disagree. Row filter (live evidence, fresh zh
    // NX12 part: layers 2..256 are BORN hidden(4), not selectable): skip only
    // layers that are empty AND hidden - they carry zero information. Empty
    // layers in an active state (work/selectable/reference) still show, so an
    // unblank-then-empty layer remains visible in the inventory.
    private static string ListLayersCmd(string[] parts)
    {
        if (_part == null) return ErrJson("no active part");
        try
        {
            NXOpen.UF.UFSession uf = NXOpen.UF.UFSession.GetUFSession();
            int work = 0;
            try { uf.Layer.AskWorkLayer(out work); } catch { }

            var byLayer = new SortedDictionary<int, List<Body>>();
            foreach (Body b in _part.Bodies)
            {
                if (!b.IsSolidBody) continue;
                NXOpen.UF.UFObj.DispProps dp;
                try { uf.Obj.AskDisplayProperties(b.Tag, out dp); }
                catch { continue; }
                List<Body> bucket;
                if (!byLayer.TryGetValue(dp.layer, out bucket))
                {
                    bucket = new List<Body>();
                    byLayer[dp.layer] = bucket;
                }
                bucket.Add(b);
            }

            var rows = new StringBuilder();
            int rowCount = 0;
            for (int l = 1; l <= 256; l++)
            {
                List<Body> bucket;
                byLayer.TryGetValue(l, out bucket);
                int nb = bucket == null ? 0 : bucket.Count;
                int st = 2;
                try { uf.Layer.AskStatus(l, out st); } catch { }
                // empty + hidden = no objects, nothing displayable: skip
                // (fresh NX12 parts are born with layers 2..256 hidden)
                if (nb == 0 && st == 4) continue;
                if (rowCount > 0) rows.Append(",");
                rowCount++;
                rows.Append("{\"layer\":").Append(l)
                  .Append(",\"status\":").Append(st)
                  .Append(",\"status_name\":\"").Append(LayerStatusName(st)).Append("\"")
                  .Append(",\"count\":").Append(nb)
                  .Append(",\"bodies\":[");
                if (bucket != null)
                {
                    bool first = true;
                    foreach (Body b in bucket)
                    {
                        if (!first) rows.Append(",");
                        first = false;
                        string id = "";
                        foreach (var kv in _bodies) if (kv.Value.Tag == b.Tag) { id = kv.Key; break; }
                        rows.Append("{\"body_id\":\"").Append(Esc(id))
                          .Append("\",\"name\":\"").Append(Esc(DisplayName(b)))
                          .Append("\",\"tag\":").Append(b.Tag)
                          .Append("}");
                    }
                }
                rows.Append("]}");
            }
            return "{\"ok\":true,\"work_layer\":" + work
                + ",\"row_count\":" + rowCount
                + ",\"rows\":[" + rows.ToString() + "]"
                + "}";
        }
        catch (Exception e)
        {
            return ErrJson("list_layers failed: " + e.Message);
        }
    }

    // nx_set_layer_status <layer> <status>
    // Whole-layer display control - the 毛坯层/成品层 显示切换 primitive:
    // status 4 blanks the layer (everything on it disappears), status 2
    // brings it back. UF_LAYER_set_status semantics: status 1 makes the
    // layer the work layer (the previous work layer drops to selectable;
    // the .NET UF wrapper has no UF_LAYER_set_work_layer - this is the only
    // work-layer route). NX refuses to blank the work layer, so pre-check
    // and say so instead of relaying the raw UF error. Read-back:
    // AskStatus before/after - a status change that did not take is an
    // error, not a success. Status names resolve Python-side; the loader
    // only accepts the integers 1..4.
    private static string SetLayerStatus(string[] parts)
    {
        if (parts.Length < 3)
            return ErrJson("usage: nx_set_layer_status <layer> <status 1..4>"
                + " (1=work 2=selectable 3=reference 4=hidden)");
        if (_part == null) return ErrJson("no active part");
        try
        {
            NXOpen.UF.UFSession uf = NXOpen.UF.UFSession.GetUFSession();
            int layer, status;
            if (!int.TryParse(parts[1], NumberStyles.Integer, CultureInfo.InvariantCulture, out layer)
                || layer < 1 || layer > 256)
                return ErrJson("layer must be an integer 1..256: " + parts[1]);
            if (!int.TryParse(parts[2], NumberStyles.Integer, CultureInfo.InvariantCulture, out status)
                || status < 1 || status > 4)
                return ErrJson("status must be an integer 1..4"
                    + " (1=work 2=selectable 3=reference 4=hidden): " + parts[2]);

            int before, work = 0;
            uf.Layer.AskStatus(layer, out before);
            try { uf.Layer.AskWorkLayer(out work); } catch { }
            if (status == 4 && (before == 1 || work == layer))
                return ErrJson("refusing to blank the work layer " + layer
                    + " (make another layer the work layer first,"
                    + " then blank this one)");

            uf.Layer.SetStatus(layer, status);
            int after;
            uf.Layer.AskStatus(layer, out after);
            if (after != status)
                return ErrJson("layer status did not take (read-back " + after
                    + " != " + status + ")");
            int newWork = work;
            try { uf.Layer.AskWorkLayer(out newWork); } catch { }
            return "{\"ok\":true,\"layer\":" + layer
                + ",\"layer_status\":" + after
                + ",\"layer_status_name\":\"" + LayerStatusName(after) + "\""
                + ",\"before\":" + before
                + ",\"work_layer\":" + newWork
                + ",\"message\":\"layer " + layer + " -> " + LayerStatusName(after) + "\""
                + "}";
        }
        catch (Exception e)
        {
            return ErrJson("set_layer_status failed: " + e.Message);
        }
    }

    // UF_LAYER status integers -> display name (English only here; the zh
    // UI terms 工作的/可选/仅可见/不可见 are resolved Python-side).
    private static string LayerStatusName(int s)
    {
        switch (s)
        {
            case 1: return "work";
            case 2: return "selectable";
            case 3: return "reference";
            case 4: return "hidden";
            default: return "status" + s;
        }
    }

    // Display name for a body: Name if set, else JournalIdentifier (the same
    // convention nx_list_bodies uses), never null.
    private static string DisplayName(NXObject o)
    {
        string n = "";
        try { n = o.Name; } catch { }
        if (string.IsNullOrEmpty(n)) { try { n = o.JournalIdentifier; } catch { } }
        return n ?? "";
    }

    // nx_create_datum_plane XY|XZ|YZ [offset=f] [flip=1]
    // nx_create_datum_plane pn <ox> <oy> <oz> <nx> <ny> <nz>
    // Fixed datum plane feature (基准面): axis-parallel plane at a signed
    // offset along the base plane's global axis (XY -> z=offset, XZ -> y=
    // offset, YZ -> x=offset; frame orientation reuses the nx_create_sketch
    // matrix conventions), or an arbitrary point+normal plane (normal
    // auto-normalized; near-zero normal rejected). 装夹/对刀基准、划线基准,
    // and the future "sketch on datum plane" prerequisite.
    // Route: Part.Datums.CreateFixedDatumPlane(origin, orthonormal matrix) -
    // NX3 factory, no builder; the factory REJECTS non-orthonormal frames,
    // so flip/point-normal frames are built by rotating 180 deg about local
    // X (det=+1) resp. Gram-Schmidt from a stable up vector. Read-back via
    // Plane.Origin/.Normal - a plane that did not land where asked is an
    // error, not a success (write-tool discipline).
    private static string CreateDatumPlane(string[] parts)
    {
        if (parts.Length < 2)
            return ErrJson("usage: nx_create_datum_plane XY|XZ|YZ [offset=f] [flip=1]"
                + " | nx_create_datum_plane pn <ox> <oy> <oz> <nx> <ny> <nz>");
        if (_part == null) return ErrJson("no active part");
        try
        {
            string mode = parts[1].Trim().ToUpperInvariant();
            double[] org = new double[3];
            double[] nrm = new double[3];
            Matrix3x3 m = new Matrix3x3();
            double[] zAxis;   // plane normal for the offset/flip math

            if (mode == "PN")
            {
                if (parts.Length < 8)
                    return ErrJson("pn form needs 6 numbers:"
                        + " nx_create_datum_plane pn <ox> <oy> <oz> <nx> <ny> <nz>");
                for (int i = 0; i < 6; i++)
                {
                    double v;
                    if (!double.TryParse(parts[2 + i], NumberStyles.Float,
                            CultureInfo.InvariantCulture, out v))
                        return ErrJson("pn value " + i + " is not a number: " + parts[2 + i]);
                    if (i < 3) org[i] = v; else nrm[i - 3] = v;
                }
                double len = Math.Sqrt(nrm[0] * nrm[0] + nrm[1] * nrm[1] + nrm[2] * nrm[2]);
                if (len < 1e-9)
                    return ErrJson("normal vector is degenerate (length "
                        + len.ToString("E2", CultureInfo.InvariantCulture) + ")");
                for (int i = 0; i < 3; i++) nrm[i] /= len;
                zAxis = nrm;
                // Gram-Schmidt from a stable up vector -> orthonormal frame
                double[] up = Math.Abs(nrm[2]) > 0.9
                    ? new double[] { 0.0, 1.0, 0.0 } : new double[] { 0.0, 0.0, 1.0 };
                double[] xx = Cross(up, nrm);
                double xl = Math.Sqrt(xx[0] * xx[0] + xx[1] * xx[1] + xx[2] * xx[2]);
                for (int i = 0; i < 3; i++) xx[i] /= xl;
                double[] yy = Cross(nrm, xx);
                m.Xx = xx[0]; m.Xy = xx[1]; m.Xz = xx[2];
                m.Yx = yy[0]; m.Yy = yy[1]; m.Yz = yy[2];
                m.Zx = nrm[0]; m.Zy = nrm[1]; m.Zz = nrm[2];
            }
            else if (mode == "XY" || mode == "XZ" || mode == "YZ")
            {
                double offset = 0.0; bool flip = false;
                for (int i = 2; i < parts.Length; i++)
                {
                    string p = parts[i];
                    int eq = p.IndexOf('=');
                    if (eq <= 0) return ErrJson("bad option: " + p);
                    string key = p.Substring(0, eq).Trim().ToLowerInvariant();
                    string val = p.Substring(eq + 1).Trim();
                    if (key == "offset")
                    {
                        if (!double.TryParse(val, NumberStyles.Float,
                                CultureInfo.InvariantCulture, out offset))
                            return ErrJson("offset is not a number: " + val);
                    }
                    else if (key == "flip") { flip = val == "1"; }
                    else return ErrJson("unknown option: " + p);
                }
                m = SketchPlaneMatrix(mode);
                zAxis = new double[] { m.Zx, m.Zy, m.Zz };
                // offset along the base plane's GLOBAL axis (XY->z, XZ->y,
                // YZ->x) - the user-facing convention, independent of the
                // frame's normal sign (XZ frame normal is -Y)
                int ax = mode == "XY" ? 2 : (mode == "XZ" ? 1 : 0);
                org[ax] = offset;
                if (flip)
                {
                    // rotate the frame 180 deg about local X (det stays +1):
                    // local y -> -y, local normal -> -normal
                    m.Yx = -m.Yx; m.Yy = -m.Yy; m.Yz = -m.Yz;
                    m.Zx = -m.Zx; m.Zy = -m.Zy; m.Zz = -m.Zz;
                    nrm = new double[] { -zAxis[0], -zAxis[1], -zAxis[2] };
                }
                else nrm = zAxis;
            }
            else return ErrJson("plane must be XY, XZ, YZ or pn: " + parts[1]);

            Point3d origin = new Point3d(org[0], org[1], org[2]);
            DatumPlane dp = _part.Datums.CreateFixedDatumPlane(origin, m);
            if (dp == null)
                return ErrJson("CreateFixedDatumPlane returned null");

            // read-back: the plane must sit where it was asked
            Point3d rbO = dp.Origin;
            Vector3d rbN = dp.Normal;
            double nl = Math.Sqrt(rbN.X * rbN.X + rbN.Y * rbN.Y + rbN.Z * rbN.Z);
            if (nl < 1e-9)
                return ErrJson("created plane reports a degenerate normal");
            double[] eN = { rbN.X / nl, rbN.Y / nl, rbN.Z / nl };
            double dot = eN[0] * nrm[0] + eN[1] * nrm[1] + eN[2] * nrm[2];
            double doErr = Math.Abs(dot - 1.0);
            double oErr = Math.Sqrt(
                (rbO.X - org[0]) * (rbO.X - org[0])
                + (rbO.Y - org[1]) * (rbO.Y - org[1])
                + (rbO.Z - org[2]) * (rbO.Z - org[2]));
            if (doErr > 1e-6 || oErr > 1e-6)
                return ErrJson("datum plane did not land where asked"
                    + " (origin err " + oErr.ToString("G3", CultureInfo.InvariantCulture)
                    + ", normal err " + doErr.ToString("G3", CultureInfo.InvariantCulture)
                    + ") - read-back normal ("
                    + eN[0].ToString("G6", CultureInfo.InvariantCulture) + ","
                    + eN[1].ToString("G6", CultureInfo.InvariantCulture) + ","
                    + eN[2].ToString("G6", CultureInfo.InvariantCulture) + ")");

            _planeCounter++;
            string pid = "PLANE_" + _planeCounter;
            try { dp.SetName(pid); } catch { }
            _planes[pid] = dp;
            // keep the exact frame (incl. flip / pn orientation) so sketches
            // and mirrors can land on this plane with its own local axes
            _planeFrames[pid] = FrameFromMatrix(org, m, new double[] { m.Zx, m.Zy, m.Zz });
            return "{\"ok\":true,\"plane_id\":\"" + Esc(pid) + "\""
                + ",\"name\":\"" + Esc(DisplayName(dp)) + "\""
                + ",\"tag\":" + dp.Tag
                + ",\"mode\":\"" + Esc(mode.ToLowerInvariant()) + "\""
                + ",\"origin\":[" + V3(rbO.X) + "," + V3(rbO.Y) + "," + V3(rbO.Z) + "]"
                + ",\"normal\":[" + V3(eN[0]) + "," + V3(eN[1]) + "," + V3(eN[2]) + "]"
                + ",\"message\":\"datum plane " + pid + " created"
                + " origin=(" + V3(rbO.X) + "," + V3(rbO.Y) + "," + V3(rbO.Z) + ")"
                + " normal=(" + V3(eN[0]) + "," + V3(eN[1]) + "," + V3(eN[2]) + ")\""
                + "}";
        }
        catch (Exception e)
        {
            return ErrJson("create_datum_plane failed: " + e.Message);
        }
    }

    // nx_create_datum_axis p2 <x1> <y1> <z1> <x2> <y2> <z2>
    // nx_create_datum_axis od <ox> <oy> <oz> <dx> <dy> <dz>
    // Fixed datum axis feature (基准轴): through two points, or point +
    // direction (direction auto-normalized, near-zero rejected). 找正/装夹
    // 基准 (车削轴线、孔轴线), companion of nx_create_datum_plane.
    // Route: Part.Datums.CreateFixedDatumAxis(p1, p2) - same DatumCollection
    // factory family as the plane (NXOpen.xml probed: Point3d x2 signature;
    // od form maps to p1=origin, p2=origin+10*unit_dir). Read-back via
    // DatumAxis.Origin/.Direction - the reported origin may be any point on
    // the line, so the verification asserts parallel direction + the origin
    // LIES ON the asked line, never a specific endpoint.
    private static string CreateDatumAxis(string[] parts)
    {
        if (parts.Length < 8)
            return ErrJson("usage: nx_create_datum_axis p2 <x1> <y1> <z1> <x2> <y2> <z2>"
                + " | nx_create_datum_axis od <ox> <oy> <oz> <dx> <dy> <dz>");
        if (_part == null) return ErrJson("no active part");
        try
        {
            string mode = parts[1].Trim().ToLowerInvariant();
            double[] a = new double[3];
            double[] b = new double[3];
            if (!double.TryParse(parts[2], NumberStyles.Float, CultureInfo.InvariantCulture, out a[0])
                || !double.TryParse(parts[3], NumberStyles.Float, CultureInfo.InvariantCulture, out a[1])
                || !double.TryParse(parts[4], NumberStyles.Float, CultureInfo.InvariantCulture, out a[2])
                || !double.TryParse(parts[5], NumberStyles.Float, CultureInfo.InvariantCulture, out b[0])
                || !double.TryParse(parts[6], NumberStyles.Float, CultureInfo.InvariantCulture, out b[1])
                || !double.TryParse(parts[7], NumberStyles.Float, CultureInfo.InvariantCulture, out b[2]))
                return ErrJson("datum axis needs 6 numbers: nx_create_datum_axis "
                    + mode + " <x1> <y1> <z1> <x2> <y2> <z2>");

            if (mode == "p2")
            {
                double d2 = 0.0;
                for (int i = 0; i < 3; i++) d2 += (b[i] - a[i]) * (b[i] - a[i]);
                if (d2 < 1e-12)
                    return ErrJson("datum axis points coincide (length "
                        + Math.Sqrt(d2).ToString("E2", CultureInfo.InvariantCulture) + ")");
            }
            else if (mode == "od")
            {
                double len = Math.Sqrt(b[0] * b[0] + b[1] * b[1] + b[2] * b[2]);
                if (len < 1e-9)
                    return ErrJson("direction vector is degenerate (length "
                        + len.ToString("E2", CultureInfo.InvariantCulture) + ")");
                for (int i = 0; i < 3; i++) b[i] = a[i] + 10.0 * b[i] / len;
            }
            else
            {
                return ErrJson("mode must be p2 (two points) or od (origin + direction):"
                    + " nx_create_datum_axis " + mode + " ...");
            }

            Point3d p1 = new Point3d(a[0], a[1], a[2]);
            Point3d p2 = new Point3d(b[0], b[1], b[2]);
            DatumAxis da = _part.Datums.CreateFixedDatumAxis(p1, p2);
            if (da == null) return ErrJson("CreateFixedDatumAxis returned null");

            // read-back: direction must be parallel (either sign), reported
            // origin must lie ON the asked line - never assert a specific
            // endpoint, NX picks its own reference point on the axis
            Point3d rbO = da.Origin;
            Vector3d rbD = da.Direction;
            double dl = Math.Sqrt(rbD.X * rbD.X + rbD.Y * rbD.Y + rbD.Z * rbD.Z);
            if (dl < 1e-9) return ErrJson("created axis reports a degenerate direction");
            double[] eD = { rbD.X / dl, rbD.Y / dl, rbD.Z / dl };
            double[] ask = { b[0] - a[0], b[1] - a[1], b[2] - a[2] };
            double al = Math.Sqrt(ask[0] * ask[0] + ask[1] * ask[1] + ask[2] * ask[2]);
            for (int i = 0; i < 3; i++) ask[i] /= al;
            double par = Math.Abs(eD[0] * ask[0] + eD[1] * ask[1] + eD[2] * ask[2]);
            double[] rel = { rbO.X - a[0], rbO.Y - a[1], rbO.Z - a[2] };
            double[] cr = Cross(rel, ask);
            double onLine = Math.Sqrt(cr[0] * cr[0] + cr[1] * cr[1] + cr[2] * cr[2]);
            if (par < 1.0 - 1e-6 || onLine > 1e-6)
                return ErrJson("datum axis did not land where asked"
                    + " (parallel err " + (1.0 - par).ToString("G3", CultureInfo.InvariantCulture)
                    + ", off-line err " + onLine.ToString("G3", CultureInfo.InvariantCulture) + ")");

            _axisCounter++;
            string aid = "AXIS_" + _axisCounter;
            try { da.SetName(aid); } catch { }
            _axes[aid] = da;
            return "{\"ok\":true,\"axis_id\":\"" + Esc(aid) + "\""
                + ",\"name\":\"" + Esc(DisplayName(da)) + "\""
                + ",\"tag\":" + da.Tag
                + ",\"mode\":\"" + Esc(mode) + "\""
                + ",\"origin\":[" + V3(rbO.X) + "," + V3(rbO.Y) + "," + V3(rbO.Z) + "]"
                + ",\"direction\":[" + V3(eD[0]) + "," + V3(eD[1]) + "," + V3(eD[2]) + "]"
                + ",\"message\":\"datum axis " + aid + " created"
                + " origin=(" + V3(rbO.X) + "," + V3(rbO.Y) + "," + V3(rbO.Z) + ")"
                + " direction=(" + V3(eD[0]) + "," + V3(eD[1]) + "," + V3(eD[2]) + ")\""
                + "}";
        }
        catch (Exception e)
        {
            return ErrJson("create_datum_axis failed: " + e.Message);
        }
    }

    // ---- work coordinate system (工作坐标系：工序坐标系/对刀点) ---------------
    // Route: NXOpen Part.WCS (reflection-probed NX12: Part.WCS exists, WCS has
    // SetOriginAndMatrix(Point3d, Matrix3x3) / CoordinateSystem / Origin /
    // Visibility; CoordinateSystem.GetDirections(out x, out y) reports the x/y
    // directions, z = cross(x,y)). The UF CSYS wrapper was also probed and is
    // marshal-clean (plain Double[] arrays, explicit out, no SymbThreadData-
    // style struct rot) - UF is only used for MapPoint, which NXOpen does not
    // offer on NX12. Matrix convention: Matrix3x3 ROWS are the local axes in
    // absolute coordinates (same convention as CreateFixedDatumPlane).

    private static double Len3(double[] v)
    {
        return Math.Sqrt(v[0] * v[0] + v[1] * v[1] + v[2] * v[2]);
    }

    private static double Dot3(double[] a, double[] b)
    {
        return a[0] * b[0] + a[1] * b[1] + a[2] * b[2];
    }

    private static bool TryNum3(string[] parts, int idx, double[] v)
    {
        for (int i = 0; i < 3; i++)
        {
            double d;
            if (!double.TryParse(parts[idx + i], NumberStyles.Float,
                    CultureInfo.InvariantCulture, out d))
                return false;
            v[i] = d;
        }
        return true;
    }

    // om form: 9 numbers fill the three axis rows (xx xy xz | yx yy yz | zx zy zz)
    private static bool TryNum9Axes(string[] parts, int idx,
        out double[] ax, out double[] ay, out double[] az)
    {
        ax = new double[3]; ay = new double[3]; az = new double[3];
        for (int i = 0; i < 9; i++)
        {
            double d;
            if (!double.TryParse(parts[idx + i], NumberStyles.Float,
                    CultureInfo.InvariantCulture, out d))
                return false;
            if (i < 3) ax[i] = d; else if (i < 6) ay[i - 3] = d; else az[i - 6] = d;
        }
        return true;
    }

    // Read the current WCS frame (origin + orthonormal local axes). Returns
    // null on success, an error message otherwise. z is derived as cross(x,y).
    private static string ReadWcsFrame(out double[] org,
        out double[] ax, out double[] ay, out double[] az)
    {
        org = new double[] { 0.0, 0.0, 0.0 };
        ax = new double[] { 1.0, 0.0, 0.0 };
        ay = new double[] { 0.0, 1.0, 0.0 };
        az = new double[] { 0.0, 0.0, 1.0 };
        WCS wcs = _part == null ? null : _part.WCS;
        if (wcs == null) return "active part reports no WCS";
        CartesianCoordinateSystem cs = wcs.CoordinateSystem;
        if (cs == null) return "WCS reports no coordinate system object";
        Vector3d xd, yd;
        cs.GetDirections(out xd, out yd);
        double xl = Math.Sqrt(xd.X * xd.X + xd.Y * xd.Y + xd.Z * xd.Z);
        double yl = Math.Sqrt(yd.X * yd.X + yd.Y * yd.Y + yd.Z * yd.Z);
        if (xl < 1e-9 || yl < 1e-9)
            return "WCS reports degenerate axis directions";
        ax = new double[] { xd.X / xl, xd.Y / xl, xd.Z / xl };
        ay = new double[] { yd.X / yl, yd.Y / yl, yd.Z / yl };
        double dxy = Dot3(ax, ay);
        if (Math.Abs(dxy) > 1e-6)
            return "WCS readback is not orthonormal (x.y="
                + dxy.ToString("G3", CultureInfo.InvariantCulture) + ")";
        az = Cross(ax, ay);
        double zl = Len3(az);
        if (zl < 1e-9) return "WCS axes are degenerate";
        for (int i = 0; i < 3; i++) az[i] /= zl;
        Point3d o = cs.Origin;
        org = new double[] { o.X, o.Y, o.Z };
        return null;
    }

    private static Matrix3x3 MatrixFromAxes(double[] ax, double[] ay, double[] az)
    {
        Matrix3x3 m = new Matrix3x3();
        m.Xx = ax[0]; m.Xy = ax[1]; m.Xz = ax[2];
        m.Yx = ay[0]; m.Yy = ay[1]; m.Yz = ay[2];
        m.Zx = az[0]; m.Zy = az[1]; m.Zz = az[2];
        return m;
    }

    // Verify the WCS actually landed where asked: origin within tol and every
    // local axis agreeing (dot >= 1-tol). Returns null or an error message.
    private static string VerifyWcsLanded(double[] org,
        double[] ax, double[] ay, double[] az, double tol)
    {
        double[] ro, rx, ry, rz;
        string err = ReadWcsFrame(out ro, out rx, out ry, out rz);
        if (err != null) return err;
        double oErr = Math.Sqrt(
            (ro[0] - org[0]) * (ro[0] - org[0])
            + (ro[1] - org[1]) * (ro[1] - org[1])
            + (ro[2] - org[2]) * (ro[2] - org[2]));
        double dxa = 1.0 - Dot3(rx, ax);
        double dya = 1.0 - Dot3(ry, ay);
        double dza = 1.0 - Dot3(rz, az);
        if (oErr > tol || dxa > tol || dya > tol || dza > tol)
            return "WCS did not land where asked (origin err "
                + oErr.ToString("G3", CultureInfo.InvariantCulture)
                + ", axis err " + Math.Max(dxa, Math.Max(dya, dza)).ToString("G3",
                    CultureInfo.InvariantCulture) + ")";
        return null;
    }

    // nx_get_wcs - read the work coordinate system (工序坐标系/对刀点读数):
    // origin + x/y/z unit axes in absolute coordinates + visibility.
    private static string GetWcs(string[] parts)
    {
        if (_part == null) return ErrJson("no active part");
        try
        {
            double[] org, ax, ay, az;
            string err = ReadWcsFrame(out org, out ax, out ay, out az);
            if (err != null) return ErrJson(err);
            WCS wcs = _part.WCS;
            return "{\"ok\":true,\"origin\":[" + V3(org[0]) + "," + V3(org[1]) + "," + V3(org[2]) + "]"
                + ",\"x_axis\":[" + V3(ax[0]) + "," + V3(ax[1]) + "," + V3(ax[2]) + "]"
                + ",\"y_axis\":[" + V3(ay[0]) + "," + V3(ay[1]) + "," + V3(ay[2]) + "]"
                + ",\"z_axis\":[" + V3(az[0]) + "," + V3(az[1]) + "," + V3(az[2]) + "]"
                + ",\"visible\":" + (wcs.Visibility ? "true" : "false")
                + ",\"message\":\"WCS origin=(" + V3(org[0]) + "," + V3(org[1]) + "," + V3(org[2])
                + ") z_axis=(" + V3(az[0]) + "," + V3(az[1]) + "," + V3(az[2]) + ")\""
                + "}";
        }
        catch (Exception e)
        {
            return ErrJson("get_wcs failed: " + e.Message);
        }
    }

    // nx_set_wcs o <ox> <oy> <oz>                    - translate, keep orientation
    // nx_set_wcs om <o..> <xx xy xz yx yy yz zx zy zz> - origin + full 3x3 (rows
    //           = axes, right-handed orthonormal; rounded input tolerated to 1e-4)
    // nx_set_wcs oz <o..> <zx zy zz>                 - origin + Z axis (x/y derived
    //           via stable up-vector Gram-Schmidt, same recipe as datum plane pn)
    // nx_set_wcs plane PLANE_<n>                     - onto a registered datum plane
    // nx_set_wcs axis AXIS_<n> <ox> <oy> <oz>        - Z along a registered datum
    //           axis at the given origin (turning / 4-axis setup)
    // nx_set_wcs reset                               - back to the absolute CSYS
    private static string SetWcs(string[] parts)
    {
        if (_part == null) return ErrJson("no active part");
        if (parts.Length < 2)
            return ErrJson("usage: nx_set_wcs o <ox> <oy> <oz>"
                + " | nx_set_wcs om <o..> <xx xy xz yx yy yz zx zy zz>"
                + " | nx_set_wcs oz <o..> <zx zy zz>"
                + " | nx_set_wcs plane PLANE_<n>"
                + " | nx_set_wcs axis AXIS_<n> <ox> <oy> <oz>"
                + " | nx_set_wcs reset");
        try
        {
            string mode = parts[1].Trim().ToLowerInvariant();
            double[] org = new double[] { 0.0, 0.0, 0.0 };
            double[] ax, ay, az;
            double tol = 1e-6;  // we computed the frame ourselves (o/oz/axis/plane/reset)

            if (mode == "reset")
            {
                ax = new double[] { 1.0, 0.0, 0.0 };
                ay = new double[] { 0.0, 1.0, 0.0 };
                az = new double[] { 0.0, 0.0, 1.0 };
            }
            else if (mode == "o")
            {
                org = new double[3];
                if (parts.Length < 5 || !TryNum3(parts, 2, org))
                    return ErrJson("o form needs 3 numbers: nx_set_wcs o <ox> <oy> <oz>");
                double[] oKeep;  // keep current orientation
                string err = ReadWcsFrame(out oKeep, out ax, out ay, out az);
                if (err != null) return ErrJson(err);
            }
            else if (mode == "om")
            {
                org = new double[3];
                if (parts.Length < 14 || !TryNum3(parts, 2, org)
                    || !TryNum9Axes(parts, 5, out ax, out ay, out az))
                    return ErrJson("om form needs 12 numbers: nx_set_wcs om"
                        + " <ox> <oy> <oz> <xx> <xy> <xz> <yx> <yy> <yz> <zx> <zy> <zz>");
                // caller-supplied matrix: validate orthonormal right-handed
                // before touching NX (rounded input tolerated to 1e-4)
                tol = 1e-4;
                double la = Len3(ax), lb = Len3(ay), lc = Len3(az);
                if (la < 1e-9 || lb < 1e-9 || lc < 1e-9)
                    return ErrJson("om matrix has a degenerate axis (lengths "
                        + la.ToString("G3", CultureInfo.InvariantCulture) + "/"
                        + lb.ToString("G3", CultureInfo.InvariantCulture) + "/"
                        + lc.ToString("G3", CultureInfo.InvariantCulture) + ")");
                for (int i = 0; i < 3; i++) { ax[i] /= la; ay[i] /= lb; az[i] /= lc; }
                double dxy = Math.Abs(Dot3(ax, ay));
                double dxz = Math.Abs(Dot3(ax, az));
                double dyz = Math.Abs(Dot3(ay, az));
                if (dxy > tol || dxz > tol || dyz > tol)
                    return ErrJson("om matrix axes are not orthogonal (|x.y|="
                        + dxy.ToString("G3", CultureInfo.InvariantCulture)
                        + " |x.z|=" + dxz.ToString("G3", CultureInfo.InvariantCulture)
                        + " |y.z|=" + dyz.ToString("G3", CultureInfo.InvariantCulture) + ")");
                double det = Dot3(ax, Cross(ay, az));
                if (Math.Abs(det - 1.0) > 1e-4)
                    return ErrJson("om matrix must be right-handed (det="
                        + det.ToString("G6", CultureInfo.InvariantCulture) + ")");
            }
            else if (mode == "oz")
            {
                org = new double[3];
                double[] z = new double[3];
                if (parts.Length < 8 || !TryNum3(parts, 2, org) || !TryNum3(parts, 5, z))
                    return ErrJson("oz form needs 6 numbers:"
                        + " nx_set_wcs oz <ox> <oy> <oz> <zx> <zy> <zz>");
                double zl = Len3(z);
                if (zl < 1e-9)
                    return ErrJson("z axis is degenerate (length "
                        + zl.ToString("E2", CultureInfo.InvariantCulture) + ")");
                for (int i = 0; i < 3; i++) z[i] /= zl;
                // stable up-vector Gram-Schmidt (same recipe as datum plane pn)
                double[] up = Math.Abs(z[2]) > 0.9
                    ? new double[] { 0.0, 1.0, 0.0 } : new double[] { 0.0, 0.0, 1.0 };
                ax = Cross(up, z);
                double xl = Len3(ax);
                if (xl < 1e-9) return ErrJson("x axis derivation failed");
                for (int i = 0; i < 3; i++) ax[i] /= xl;
                ay = Cross(z, ax);
                az = z;
            }
            else if (mode == "plane")
            {
                if (parts.Length < 3)
                    return ErrJson("plane form needs a PLANE_<n> id:"
                        + " nx_set_wcs plane PLANE_<n>");
                string pid = parts[2].Trim().ToUpperInvariant();
                PlaneFrame pf;
                if (!_planeFrames.TryGetValue(pid, out pf))
                {
                    string known = _planeFrames.Count > 0
                        ? " (registered planes: " + string.Join(", ", new List<string>(_planeFrames.Keys).ToArray()) + ")"
                        : " (no planes registered this session - create one with nx_create_datum_plane)";
                    return ErrJson("unknown plane " + pid + known);
                }
                org = new double[] { pf.O[0], pf.O[1], pf.O[2] };
                ax = new double[] { pf.X[0], pf.X[1], pf.X[2] };
                ay = new double[] { pf.Y[0], pf.Y[1], pf.Y[2] };
                az = new double[] { pf.Z[0], pf.Z[1], pf.Z[2] };
            }
            else if (mode == "axis")
            {
                if (parts.Length < 6)
                    return ErrJson("axis form needs an AXIS_<n> id and an origin:"
                        + " nx_set_wcs axis AXIS_<n> <ox> <oy> <oz>");
                string aid = parts[2].Trim().ToUpperInvariant();
                DatumAxis da;
                if (!_axes.TryGetValue(aid, out da))
                {
                    string known = _axes.Count > 0
                        ? " (registered axes: " + string.Join(", ", new List<string>(_axes.Keys).ToArray()) + ")"
                        : " (no axes registered this session - create one with nx_create_datum_axis)";
                    return ErrJson("unknown axis " + aid + known);
                }
                org = new double[3];
                if (!TryNum3(parts, 3, org))
                    return ErrJson("axis form needs an origin:"
                        + " nx_set_wcs axis AXIS_<n> <ox> <oy> <oz>");
                Vector3d d = da.Direction;
                double[] z = UnitVec(d.X, d.Y, d.Z);
                if (z == null)
                    return ErrJson("datum axis reports a degenerate direction");
                double[] up = Math.Abs(z[2]) > 0.9
                    ? new double[] { 0.0, 1.0, 0.0 } : new double[] { 0.0, 0.0, 1.0 };
                ax = Cross(up, z);
                double xl = Len3(ax);
                if (xl < 1e-9) return ErrJson("x axis derivation failed");
                for (int i = 0; i < 3; i++) ax[i] /= xl;
                ay = Cross(z, ax);
                az = z;
            }
            else
            {
                return ErrJson("mode must be o, om, oz, plane, axis or reset: " + parts[1]);
            }

            _part.WCS.SetOriginAndMatrix(
                new Point3d(org[0], org[1], org[2]), MatrixFromAxes(ax, ay, az));

            string verr = VerifyWcsLanded(org, ax, ay, az, tol);
            if (verr != null) return ErrJson(verr);

            return "{\"ok\":true,\"mode\":\"" + Esc(mode) + "\""
                + ",\"origin\":[" + V3(org[0]) + "," + V3(org[1]) + "," + V3(org[2]) + "]"
                + ",\"x_axis\":[" + V3(ax[0]) + "," + V3(ax[1]) + "," + V3(ax[2]) + "]"
                + ",\"y_axis\":[" + V3(ay[0]) + "," + V3(ay[1]) + "," + V3(ay[2]) + "]"
                + ",\"z_axis\":[" + V3(az[0]) + "," + V3(az[1]) + "," + V3(az[2]) + "]"
                + ",\"message\":\"WCS set (" + Esc(mode) + ")"
                + " origin=(" + V3(org[0]) + "," + V3(org[1]) + "," + V3(org[2]) + ")"
                + " z_axis=(" + V3(az[0]) + "," + V3(az[1]) + "," + V3(az[2]) + ")\""
                + "}";
        }
        catch (Exception e)
        {
            return ErrJson("set_wcs failed: " + e.Message);
        }
    }

    private static double[] UnitVec(double x, double y, double z)
    {
        double l = Math.Sqrt(x * x + y * y + z * z);
        if (l < 1e-12) return null;
        return new double[] { x / l, y / l, z / l };
    }

    // nx_map_point a2w|w2a <x> <y> <z> - UF_CSYS_map_point between the absolute
    // CSYS of the displayed part and its WCS (对刀点换算: 模型绝对坐标与工序
    // WCS 坐标互转). Constants from uf_csys.h: UF_CSYS_ROOT_COORDS=1 (ABS of
    // the displayed part), UF_CSYS_ROOT_WCS_COORDS=3 (WCS of the displayed
    // part). Self-verified by mapping the result back - the round trip must
    // reproduce the input within 1e-9.
    private static string MapPointCmd(string[] parts)
    {
        if (_part == null) return ErrJson("no active part");
        if (parts.Length < 5)
            return ErrJson("usage: nx_map_point a2w|w2a <x> <y> <z>");
        try
        {
            string mode = parts[1].Trim().ToLowerInvariant();
            if (mode != "a2w" && mode != "w2a")
                return ErrJson("mode must be a2w (absolute->WCS) or w2a (WCS->absolute): "
                    + parts[1]);
            double[] pt = new double[3];
            if (!TryNum3(parts, 2, pt))
                return ErrJson("point needs 3 numbers: nx_map_point " + mode + " <x> <y> <z>");
            const int ufCsysRoot = 1;      // UF_CSYS_ROOT_COORDS (uf_csys.h)
            const int ufCsysRootWcs = 3;   // UF_CSYS_ROOT_WCS_COORDS
            int from = mode == "a2w" ? ufCsysRoot : ufCsysRootWcs;
            int to = mode == "a2w" ? ufCsysRootWcs : ufCsysRoot;
            NXOpen.UF.UFSession uf = NXOpen.UF.UFSession.GetUFSession();
            // .NET wrapper: output arrays are [Out]-attributed by-value arrays -
            // pass preallocated buffers, NOT out parameters (same convention as
            // Modl.AskBoundingBox)
            double[] mapped = new double[3];
            uf.Csys.MapPoint(from, pt, to, mapped);
            double[] back = new double[3];
            uf.Csys.MapPoint(to, mapped, from, back);
            double rtErr = 0.0;
            for (int i = 0; i < 3; i++)
                rtErr = Math.Max(rtErr, Math.Abs(back[i] - pt[i]));
            if (rtErr > 1e-9)
                return ErrJson("map_point round-trip failed (err "
                    + rtErr.ToString("G3", CultureInfo.InvariantCulture) + ")");
            double[] abs = mode == "a2w" ? pt : mapped;
            double[] wcs = mode == "a2w" ? mapped : pt;
            return "{\"ok\":true,\"mode\":\"" + Esc(mode) + "\""
                + ",\"abs\":[" + V3(abs[0]) + "," + V3(abs[1]) + "," + V3(abs[2]) + "]"
                + ",\"wcs\":[" + V3(wcs[0]) + "," + V3(wcs[1]) + "," + V3(wcs[2]) + "]"
                + ",\"message\":\"map_point " + Esc(mode)
                + " abs=(" + V3(abs[0]) + "," + V3(abs[1]) + "," + V3(abs[2]) + ")"
                + " wcs=(" + V3(wcs[0]) + "," + V3(wcs[1]) + "," + V3(wcs[2]) + ")\""
                + "}";
        }
        catch (Exception e)
        {
            return ErrJson("map_point failed: " + e.Message);
        }
    }

    private static double[] Cross(double[] a, double[] b)
    {
        return new double[]
        {
            a[1] * b[2] - a[2] * b[1],
            a[2] * b[0] - a[0] * b[2],
            a[0] * b[1] - a[1] * b[0],
        };
    }

    private static string V3(double v)
    {
        // 13 decimals: unit-normal echoes must round-trip at ~1e-9 tolerance
        return v.ToString("0.#############", CultureInfo.InvariantCulture);
    }

    // Reflection probe: what does this NX build expose for reading the
    // current graphics-area selection? Dumps UI properties plus every
    // candidate selection-manager member, so the reflux route is chosen from
    // evidence instead of API-doc guesses (probe methodology, 经验总结档案).
    private static string ProbeUiSelection()
    {
        var sb = new StringBuilder();
        sb.Append("{\"ok\":true");
        try
        {
            var ui = UI.GetUI();
            sb.Append(",\"ui_type\":\"").Append(Esc(ui.GetType().FullName)).Append("\"");
            sb.Append(",\"ui_properties\":[");
            bool first = true;
            foreach (var p in ui.GetType().GetProperties())
            {
                if (!first) sb.Append(",");
                first = false;
                sb.Append("\"").Append(Esc(p.Name + ":" + p.PropertyType.Name)).Append("\"");
            }
            sb.Append("]");
            foreach (string pname in new string[] { "SelectionManager", "Selection", "UISelectionManager" })
            {
                var pi = ui.GetType().GetProperty(pname);
                if (pi == null) continue;
                object mgr = null;
                string err = "";
                try { mgr = pi.GetValue(ui, null); }
                catch (Exception e) { err = e.Message; }
                sb.Append(",\"").Append(pname).Append("\":{");
                if (mgr == null)
                {
                    sb.Append("\"null\":true");
                    if (err != "") sb.Append(",\"err\":\"").Append(Esc(err)).Append("\"");
                }
                else
                {
                    sb.Append("\"type\":\"").Append(Esc(mgr.GetType().FullName)).Append("\",\"members\":[");
                    bool f2 = true;
                    foreach (var m in mgr.GetType().GetProperties())
                    {
                        if (!f2) sb.Append(",");
                        f2 = false;
                        sb.Append("\"p:").Append(Esc(m.Name + ":" + m.PropertyType.Name)).Append("\"");
                    }
                    foreach (var m in mgr.GetType().GetMethods())
                    {
                        if (!f2) sb.Append(",");
                        f2 = false;
                        sb.Append("\"m:").Append(Esc(m.Name)).Append("\"");
                    }
                    sb.Append("]");
                    var so = mgr.GetType().GetProperty("SelectedObjects");
                    if (so != null)
                    {
                        try
                        {
                            object val = so.GetValue(mgr, null);
                            int n = 0;
                            var arr = val as System.Collections.IEnumerable;
                            if (arr != null) foreach (object o in arr) n++;
                            sb.Append(",\"selected_objects_count\":").Append(n);
                        }
                        catch (Exception e)
                        {
                            sb.Append(",\"selected_objects_err\":\"").Append(Esc(e.Message)).Append("\"");
                        }
                    }
                }
                sb.Append("}");
            }
        }
        catch (Exception e)
        {
            sb.Append(",\"err\":\"").Append(Esc(e.Message)).Append("\"");
        }
        sb.Append("}");
        return sb.ToString();
    }

    private static object FindSelectionManager(out string route)
    {
        route = "";
        try
        {
            var ui = UI.GetUI();
            foreach (string pname in new string[] { "SelectionManager", "Selection" })
            {
                var pi = ui.GetType().GetProperty(pname);
                if (pi == null) continue;
                object mgr = null;
                try { mgr = pi.GetValue(ui, null); } catch { mgr = null; }
                if (mgr == null) continue;
                route = pname;
                return mgr;
            }
        }
        catch { }
        return null;
    }

    private static object[] ToObjectArray(object value)
    {
        var arr = value as System.Collections.IEnumerable;
        if (arr == null) return null;
        object[] oa = value as object[];
        if (oa != null) return oa;
        var list = new System.Collections.Generic.List<object>();
        foreach (object o in arr) list.Add(o);
        return list.ToArray();
    }

    private static object[] ReadSelectedObjects(object mgr)
    {
        if (mgr == null) return null;
        // Probed route (nx_probe_uisel, NX 12): UI.SelectionManager is of type
        // NXOpen.Selection with GetNumSelectedObjects() + GetSelectedObject(i).
        // An EMPTY selection is a valid read (empty array), not a route
        // failure - null is reserved for "this route could not read".
        try
        {
            var mNum = mgr.GetType().GetMethod("GetNumSelectedObjects", new System.Type[0]);
            if (mNum != null)
            {
                int n = System.Convert.ToInt32(mNum.Invoke(mgr, null));
                var mGet = mgr.GetType().GetMethod("GetSelectedObject", new System.Type[] { typeof(int) });
                if (mGet == null)
                    mGet = mgr.GetType().GetMethod("GetSelectedTaggedObject", new System.Type[] { typeof(int) });
                if (mGet != null)
                {
                    var list = new System.Collections.Generic.List<object>();
                    for (int i = 0; i < n; i++)
                    {
                        try { list.Add(mGet.Invoke(mgr, new object[] { i })); } catch { }
                    }
                    return list.ToArray();
                }
            }
        }
        catch { }
        // Generic fallbacks for other NX builds: SelectedObjects property /
        // GetSelectedObjects() method.
        try
        {
            var pi = mgr.GetType().GetProperty("SelectedObjects");
            if (pi != null)
            {
                object[] arr = ToObjectArray(pi.GetValue(mgr, null));
                if (arr != null) return arr;
            }
        }
        catch { }
        try
        {
            var mi = mgr.GetType().GetMethod("GetSelectedObjects", new System.Type[0]);
            if (mi != null) return ToObjectArray(mi.Invoke(mgr, null));
        }
        catch { }
        return null;
    }

    private static string SelectionEntityJson(object o)
    {
        var face = o as Face;
        var edge = o as Edge;
        var body = o as Body;
        var sb = new StringBuilder();
        if (face != null)
        {
            Body owner = null;
            try { owner = face.GetBody(); } catch { owner = null; }
            if (owner == null) owner = FindOwningBody(face);
            string bid = (owner != null) ? BodyIdOf(owner) : "";
            int idx = FaceIndexInBody(owner, face);
            string ftype = "";
            try { ftype = face.SolidFaceType.ToString(); } catch { }
            int count = 0;
            string err = "";
            string owners = (owner != null) ? OwnersJson(face, out count, out err) : "[]";
            sb.Append("{\"kind\":\"face\",\"tag\":").Append(face.Tag)
              .Append(",\"body_id\":\"").Append(Esc(bid)).Append("\"")
              .Append(",\"face_index\":").Append(idx)
              .Append(",\"face_type\":\"").Append(Esc(ftype)).Append("\"")
              .Append(",\"owner_count\":").Append(count)
              .Append(",\"made_by\":").Append(owners)
              .Append(",\"err\":\"").Append(Esc(err)).Append("\"")
              .Append("}");
            return sb.ToString();
        }
        if (edge != null)
        {
            Body owner = null;
            try { owner = edge.GetBody(); } catch { owner = null; }
            if (owner == null) owner = FindOwningBodyOfEdge(edge);
            string bid = (owner != null) ? BodyIdOf(owner) : "";
            int idx = EdgeIndexInBody(owner, edge);
            sb.Append("{\"kind\":\"edge\",\"tag\":").Append(edge.Tag)
              .Append(",\"body_id\":\"").Append(Esc(bid)).Append("\"")
              .Append(",\"edge_index\":").Append(idx)
              .Append(",\"err\":\"\"")
              .Append("}");
            return sb.ToString();
        }
        if (body != null)
        {
            string bid = BodyIdOf(body);
            string name = "";
            try { name = body.Name ?? ""; } catch { }
            sb.Append("{\"kind\":\"body\",\"tag\":").Append(body.Tag)
              .Append(",\"body_id\":\"").Append(Esc(bid)).Append("\"")
              .Append(",\"name\":\"").Append(Esc(name)).Append("\"")
              .Append(",\"err\":\"\"")
              .Append("}");
            return sb.ToString();
        }
        string typeName = (o == null) ? "null" : o.GetType().Name;
        TaggedObject t = o as TaggedObject;
        string tag = (t != null) ? t.Tag.ToString() : "0";
        sb.Append("{\"kind\":\"").Append(Esc(typeName)).Append("\",\"tag\":").Append(tag)
          .Append(",\"err\":\"\"")
          .Append("}");
        return sb.ToString();
    }

    private static Body FindOwningBodyOfEdge(Edge edge)
    {
        try
        {
            Body[] all = _part.Bodies.ToArray();
            foreach (Body b in all)
            {
                try
                {
                    Edge[] es = b.GetEdges();
                    foreach (Edge e in es) { if (e.Tag == edge.Tag) return b; }
                }
                catch { }
            }
        }
        catch { }
        return null;
    }

    // nx_get_selection: read the user's current graphics-area selection.
    // Route is discovered by reflection (see nx_probe_uisel); every failure
    // stays a named fact in the response instead of a silent empty list.
    private static string GetSelection()
    {
        if (_part == null) return ErrJson("no active part");
        string route = "";
        object mgr = FindSelectionManager(out route);
        var sb = new StringBuilder();
        sb.Append("{\"ok\":true,\"route\":\"").Append(Esc(route)).Append("\"");
        if (mgr == null)
        {
            sb.Append(",\"count\":0,\"selection\":[],\"note\":\"no selection-manager route found on this NX build; run nx_probe_uisel\"}");
            return sb.ToString();
        }
        object[] objs = ReadSelectedObjects(mgr);
        if (objs == null)
        {
            sb.Append(",\"count\":0,\"selection\":[],\"note\":\"selection manager responded but no SelectedObjects member; run nx_probe_uisel\"}");
            return sb.ToString();
        }
        sb.Append(",\"count\":").Append(objs.Length).Append(",\"selection\":[");
        bool first = true;
        foreach (object o in objs)
        {
            if (!first) sb.Append(",");
            first = false;
            sb.Append(SelectionEntityJson(o));
        }
        sb.Append("]}");
        return sb.ToString();
    }

    private static string ProbeFace(string[] parts)
    {
        if (parts.Length < 3) return ErrJson("usage: nx_probe_face <body_id> <face_index>");
        Body body = GetBody(parts[1]);
        Face[] faces = body.GetFaces();
        int fi = (int)double.Parse(parts[2], CultureInfo.InvariantCulture);
        if (fi < 0 || fi >= faces.Length) return ErrJson("face index out of range 0.." + (faces.Length - 1));
        NXOpen.UF.UFSession uf = NXOpen.UF.UFSession.GetUFSession();
        Tag fTag = faces[fi].Tag;
        int ftype = 0;
        double[] fPoint = new double[3];
        double[] fDir = new double[3];
        double[] fBox = new double[6];
        double fRad = 0.0, fRadData = 0.0;
        int fNorm = 0;
        uf.Modl.AskFaceData(fTag, out ftype, fPoint, fDir, fBox, out fRad, out fRadData, out fNorm);
        double[] mm = new double[4];
        string mmErr = "";
        try { uf.Modl.AskFaceUvMinmax(fTag, mm); } catch (Exception e) { mmErr = e.Message; }
        double[] uv = new double[2];
        double[] pt = new double[3];
        double[] u1 = new double[3];
        double[] v1 = new double[3];
        double[] u2 = new double[3];
        double[] v2 = new double[3];
        double[] nm = new double[3];
        double[] rr = new double[2];
        string fpErr = "";
        try { uf.Modl.AskFaceProps(fTag, uv, pt, u1, v1, u2, v2, nm, rr); }
        catch (Exception e) { fpErr = e.Message; }
        double[] uvB = new double[2] { 1.0, 1.0 };
        double[] ptB = new double[3];
        double[] nmB = new double[3];
        double[] rrB = new double[2];
        string fpErrB = "";
        try { uf.Modl.AskFaceProps(fTag, uvB, ptB, u1, v1, u2, v2, nmB, rrB); }
        catch (Exception e) { fpErrB = e.Message; }
        var sb = new StringBuilder();
        sb.Append("{\"ok\":true,\"uf_type\":").Append(ftype)
          .Append(",\"rad\":").Append(F(fRad))
          .Append(",\"uvminmax\":[").Append(F(mm[0])).Append(",").Append(F(mm[1]))
          .Append(",").Append(F(mm[2])).Append(",").Append(F(mm[3])).Append("]")
          .Append(",\"uvminmax_err\":\"").Append(Esc(mmErr)).Append("\"")
          .Append(",\"at00\":{\"pt\":[").Append(F(pt[0])).Append(",").Append(F(pt[1]))
          .Append(",").Append(F(pt[2])).Append("]")
          .Append(",\"normal\":[").Append(F(nm[0])).Append(",").Append(F(nm[1]))
          .Append(",").Append(F(nm[2])).Append("]")
          .Append(",\"radii\":[").Append(F(rr[0])).Append(",").Append(F(rr[1])).Append("]")
          .Append(",\"err\":\"").Append(Esc(fpErr)).Append("\"}")
          .Append(",\"at11\":{\"pt\":[").Append(F(ptB[0])).Append(",").Append(F(ptB[1]))
          .Append(",").Append(F(ptB[2])).Append("]")
          .Append(",\"normal\":[").Append(F(nmB[0])).Append(",").Append(F(nmB[1]))
          .Append(",").Append(F(nmB[2])).Append("]")
          .Append(",\"radii\":[").Append(F(rrB[0])).Append(",").Append(F(rrB[1])).Append("]")
          .Append(",\"err\":\"").Append(Esc(fpErrB)).Append("\"}")
          .Append("}");
        return sb.ToString();
    }

    // One AskFaceProps evaluation at (u,v): point + unit normal + the two
    // principal curvature radii. Plain double-array out pattern, same as the
    // proven AskFaceData call (marshal-safe, no strings/nested structs).
    private static bool FacePropsAt(NXOpen.UF.UFSession uf, Tag fTag,
        double u, double v, double[] pt, double[] normal, double[] radii)
    {
        double[] uv = new double[2] { u, v };
        double[] u1 = new double[3];
        double[] v1 = new double[3];
        double[] u2 = new double[3];
        double[] v2 = new double[3];
        try
        {
            uf.Modl.AskFaceProps(fTag, uv, pt, u1, v1, u2, v2, normal, radii);
            return true;
        }
        catch { return false; }
    }

    // Axial component of the point displacement across a param range at a
    // fixed second parameter. ~0 when the param is the angular one, the
    // axial extent when it is the axial one.
    private static double AxialSpan(NXOpen.UF.UFSession uf, Tag fTag,
        double ua, double ub, double v, double[] axisDir)
    {
        double[] pa = new double[3];
        double[] na = new double[3];
        double[] ra = new double[2];
        double[] pb = new double[3];
        double[] nb = new double[3];
        double[] rb = new double[2];
        if (!FacePropsAt(uf, fTag, ua, v, pa, na, ra)) return 0.0;
        if (!FacePropsAt(uf, fTag, ub, v, pb, nb, rb)) return 0.0;
        double d = (pb[0] - pa[0]) * axisDir[0]
                 + (pb[1] - pa[1]) * axisDir[1]
                 + (pb[2] - pa[2]) * axisDir[2];
        return Math.Abs(d);
    }

    // Fit a circular cylinder wall to an arbitrary face by sampling.
    // Returns "" on success (fills R, axisPt, axisDir, depth, theta) or a
    // short rejection reason ("planar", "radius varies", ...).
    private static string FitCylinder(NXOpen.UF.UFSession uf, Tag fTag,
        double[] fBox, ref double R, double[] axisPt, double[] axisDir,
        ref double depth, ref double theta)
    {
        double[] mm = new double[4];
        try { uf.Modl.AskFaceUvMinmax(fTag, mm); }
        catch (Exception e) { return "uvminmax: " + e.Message; }
        // Probed 2026-11-06: the .NET wrapper fills [umin, umax, vmin, vmax]
        // (NOT the doc order [umin, vmin, umax, vmax]). Param scales are
        // arbitrary for B-surfaces (a 100 mm plate came back as [0, 0.1]),
        // so always sample by range fraction.
        double u0 = mm[0], u1 = mm[1], v0 = mm[2], v1 = mm[3];
        if (!(u1 > u0) || !(v1 > v0)) return "degenerate uv";
        double du = u1 - u0, dv = v1 - v0;

        double[] us = new double[3] { u0 + 0.17 * du, u0 + 0.5 * du, u0 + 0.83 * du };
        double[] vs = new double[2] { v0 + 0.25 * dv, v0 + 0.75 * dv };
        double[,] pts = new double[6, 3];
        double[,] nrm = new double[6, 3];
        double[] rfin = new double[6];
        for (int k = 0; k < 6; k++)
        {
            double[] pt = new double[3];
            double[] nm = new double[3];
            double[] rr = new double[2];
            if (!FacePropsAt(uf, fTag, us[k % 3], vs[k / 3], pt, nm, rr))
                return "props failed";
            double a = Math.Abs(rr[0]), b = Math.Abs(rr[1]);
            double rbig = Math.Max(a, b);
            // Probed: a planar face reports BOTH principal radii as NX's
            // infinite-radius constant (~3.94e8 mm); a cylinder reports
            // {R, infinite}. So the finite radius is the SMALLER one, and
            // the infinite one must dwarf it.
            if (rbig > 1e7 && Math.Min(a, b) > 0.02 * rbig) return "planar";
            if (Math.Min(a, b) > 0.02 * rbig) return "double curved";
            rfin[k] = Math.Min(a, b);
            for (int c = 0; c < 3; c++) { pts[k, c] = pt[c]; nrm[k, c] = nm[c]; }
        }
        double Rm = 0.0;
        for (int k = 0; k < 6; k++) Rm += rfin[k];
        Rm /= 6.0;
        if (Rm <= 1e-9) return "zero radius";
        for (int k = 0; k < 6; k++)
            if (Math.Abs(rfin[k] - Rm) > 0.01 * Rm) return "radius varies";
        R = Rm;

        // axis direction from the most separated normal pair
        int bi = 0, bj = 1;
        double best = -1.0;
        for (int a = 0; a < 6; a++)
        {
            for (int b = a + 1; b < 6; b++)
            {
                double cx = nrm[a, 1] * nrm[b, 2] - nrm[a, 2] * nrm[b, 1];
                double cy = nrm[a, 2] * nrm[b, 0] - nrm[a, 0] * nrm[b, 2];
                double cz = nrm[a, 0] * nrm[b, 1] - nrm[a, 1] * nrm[b, 0];
                double m = Math.Sqrt(cx * cx + cy * cy + cz * cz);
                if (m > best) { best = m; bi = a; bj = b; }
            }
        }
        if (best < 0.05) return "degenerate normals";
        axisDir[0] = (nrm[bi, 1] * nrm[bj, 2] - nrm[bi, 2] * nrm[bj, 1]) / best;
        axisDir[1] = (nrm[bi, 2] * nrm[bj, 0] - nrm[bi, 0] * nrm[bj, 2]) / best;
        axisDir[2] = (nrm[bi, 0] * nrm[bj, 1] - nrm[bi, 1] * nrm[bj, 0]) / best;

        // axis position: P +/- R*n is the same global line; the sign that
        // makes the candidates collinear along axisDir wins
        int bk = (bi + 2) % 6;   // third sample for the consistency check
        double tol = 0.02 * R + 0.005;
        double tol3 = 0.05 * R + 0.01;
        bool found = false;
        for (int s = 0; s < 2 && !found; s++)
        {
            double sg = (s == 0) ? 1.0 : -1.0;
            double[] A1 = new double[3] {
                pts[bi, 0] + sg * R * nrm[bi, 0],
                pts[bi, 1] + sg * R * nrm[bi, 1],
                pts[bi, 2] + sg * R * nrm[bi, 2] };
            double[] A2 = new double[3] {
                pts[bj, 0] + sg * R * nrm[bj, 0],
                pts[bj, 1] + sg * R * nrm[bj, 1],
                pts[bj, 2] + sg * R * nrm[bj, 2] };
            double dx = A2[0] - A1[0], dy = A2[1] - A1[1], dz = A2[2] - A1[2];
            double t = dx * axisDir[0] + dy * axisDir[1] + dz * axisDir[2];
            double px = dx - t * axisDir[0];
            double py = dy - t * axisDir[1];
            double pz = dz - t * axisDir[2];
            if (Math.Sqrt(px * px + py * py + pz * pz) > tol) continue;
            double[] A3 = new double[3] {
                pts[bk, 0] + sg * R * nrm[bk, 0],
                pts[bk, 1] + sg * R * nrm[bk, 1],
                pts[bk, 2] + sg * R * nrm[bk, 2] };
            double dx3 = A3[0] - A1[0], dy3 = A3[1] - A1[1], dz3 = A3[2] - A1[2];
            double t3 = dx3 * axisDir[0] + dy3 * axisDir[1] + dz3 * axisDir[2];
            double qx = dx3 - t3 * axisDir[0];
            double qy = dy3 - t3 * axisDir[1];
            double qz = dz3 - t3 * axisDir[2];
            if (Math.Sqrt(qx * qx + qy * qy + qz * qz) > tol3) continue;
            axisPt[0] = A1[0];
            axisPt[1] = A1[1];
            axisPt[2] = A1[2];
            found = true;
        }
        if (!found) return "no consistent axis";

        // depth: axial extent across each param range (the angular param
        // gives ~0, the axial one the true extent). Probe the exact bounds
        // first; fall back to a 0.1%-inset pair scaled back up if the
        // boundary evaluation is rejected (trimmed-face edges).
        double spanU = AxialSpan(uf, fTag, u0, u1, v0 + 0.5 * dv, axisDir);
        if (spanU <= 0.0)
            spanU = AxialSpan(uf, fTag, u0 + 0.001 * du, u1 - 0.001 * du,
                v0 + 0.5 * dv, axisDir) / 0.998;
        double spanV = AxialSpanV(uf, fTag, u0 + 0.5 * du, v0, v1, axisDir);
        if (spanV <= 0.0)
            spanV = AxialSpanV(uf, fTag, u0 + 0.5 * du,
                v0 + 0.001 * dv, v1 - 0.001 * dv, axisDir) / 0.998;
        depth = Math.Max(spanU, spanV);
        if (depth <= 1e-9) return "zero axial extent";

        // angular coverage: walk the param whose axial span is the smaller
        theta = AngularSweep(uf, fTag,
            (spanU <= spanV) ? 0 : 1,
            u0, du, v0, dv, axisDir);
        return "";
    }

    // Axial span across a v range at fixed u (v is the moving parameter).
    private static double AxialSpanV(NXOpen.UF.UFSession uf, Tag fTag,
        double u, double va, double vb, double[] axisDir)
    {
        double[] pa = new double[3];
        double[] na = new double[3];
        double[] ra = new double[2];
        double[] pb = new double[3];
        double[] nb = new double[3];
        double[] rb = new double[2];
        if (!FacePropsAt(uf, fTag, u, va, pa, na, ra)) return 0.0;
        if (!FacePropsAt(uf, fTag, u, vb, pb, nb, rb)) return 0.0;
        double d = (pb[0] - pa[0]) * axisDir[0]
                 + (pb[1] - pa[1]) * axisDir[1]
                 + (pb[2] - pa[2]) * axisDir[2];
        return Math.Abs(d);
    }

    // Total angular coverage of the wall around the axis, walked over the
    // angular parameter (whichParam: 0 = u, 1 = v) in 8 steps. ~2*pi for a
    // full wall, less for partial (cross-drilled / milled) walls.
    private static double AngularSweep(NXOpen.UF.UFSession uf, Tag fTag,
        int whichParam, double u0, double du, double v0, double dv,
        double[] axisDir)
    {
        double[] p0 = new double[3];
        double[] n0 = new double[3];
        double[] r0 = new double[2];
        double[] p1 = new double[3];
        double[] n1 = new double[3];
        double[] r1 = new double[2];
        double total = 0.0;
        int N = 8;
        bool havePrev = false;
        for (int s = 0; s <= N; s++)
        {
            double f = 0.02 + 0.96 * ((double)s / (double)N);
            double uu, vv;
            if (whichParam == 0) { uu = u0 + f * du; vv = v0 + 0.5 * dv; }
            else { uu = u0 + 0.5 * du; vv = v0 + f * dv; }
            if (!FacePropsAt(uf, fTag, uu, vv, p1, n1, r1)) break;
            if (havePrev)
            {
                double dot = n0[0] * n1[0] + n0[1] * n1[1] + n0[2] * n1[2];
                double cx = n0[1] * n1[2] - n0[2] * n1[1];
                double cy = n0[2] * n1[0] - n0[0] * n1[2];
                double cz = n0[0] * n1[1] - n0[1] * n1[0];
                double sgn = cx * axisDir[0] + cy * axisDir[1] + cz * axisDir[2];
                double ang = Math.Atan2(sgn, dot);
                total += Math.Abs(ang);
            }
            for (int c = 0; c < 3; c++) { p0[c] = p1[c]; n0[c] = n1[c]; }
            havePrev = true;
        }
        return total;
    }

    private static string EdgeBlend(string[] parts)
    {
        if (parts.Length < 3) return ErrJson("usage: nx_edge_blend <body_id> <radius> [edge_indices csv]");
        Body body = GetBody(parts[1]);
        double r = D(parts[2]);
        int[] idx = parts.Length > 3 ? ParseIndices(parts[3]) : null;
        int done = BlendChamfer(body, r, idx, true);
        return OkJson("edge_blend done=" + done);
    }

    private static string Chamfer(string[] parts)
    {
        if (parts.Length < 3) return ErrJson("usage: nx_chamfer <body_id> <offset> [edge_indices csv]");
        Body body = GetBody(parts[1]);
        double off = D(parts[2]);
        int[] idx = parts.Length > 3 ? ParseIndices(parts[3]) : null;
        int done = BlendChamfer(body, off, idx, false);
        return OkJson("chamfer done=" + done);
    }

    // Strict body resolution for MUTATING booleans: no silent fallback.
    // GetBody falls back to the first solid body for unknown ids, which is
    // tolerable for read-only tools but let a stale "BODY_1" (registered
    // before a part switch / reopen) silently unite wrong geometry -
    // caught live 2026-11-11: tool body consumed, zero volume added.
    private static Body ResolveBodyStrict(string id, string role)
    {
        if (string.IsNullOrEmpty(id)) throw new Exception("empty " + role + " body id");
        Body b;
        if (_bodies.TryGetValue(id, out b))
        {
            if (_part != null)
            {
                foreach (Body cur in _part.Bodies.ToArray())
                    if (cur.Tag.Equals(b.Tag)) return b;
            }
            throw new Exception(id + " is stale (part switched or reopened since it was registered); see nx_list_bodies");
        }
        throw new Exception("unknown " + role + " body id: " + id + " (see nx_list_bodies)");
    }

    private static string Unite(string[] parts)
    {
        if (parts.Length < 3) return ErrJson("usage: nx_unite <target_body_id> <tool_body_ids csv>");
        if (_part == null) return ErrJson("no active part");
        Body target;
        try { target = ResolveBodyStrict(parts[1], "target"); }
        catch (Exception e) { return ErrJson(e.Message); }
        List<Body> tools = new List<Body>();
        string[] ids = parts[2].Split(',');
        foreach (string id in ids)
        {
            string t = id.Trim();
            if (t.Length == 0) continue;
            try { tools.Add(ResolveBodyStrict(t, "tool")); }
            catch (Exception e) { return ErrJson(e.Message); }
        }
        if (tools.Count == 0) return ErrJson("no tool bodies given");
        try
        {
            if (_session == null) _session = Session.GetSession();
            NXOpen.UF.UFSession uf = NXOpen.UF.UFSession.GetUFSession();

            // UF_MODL_unite_bodies route (2026-11-11). The .NET route
            // (Features.CreateBooleanBuilder + bld.Tools.Add) commits OK but
            // leaves the UNITE feature SUPPRESSED on NX12: every body then
            // reads GetFaces()=0 and the next feature dies with "cannot add
            // features to the tool body of a suppressed boolean" (blocked
            // items doc #10). Plain target-absorbs-tool UF booleans are the
            // same machinery as CreateBlock1/CreateCylinder, which never
            // showed this state corruption in this loader.
            int facesBefore = 0;
            try { facesBefore = target.GetFaces().Length; } catch { }
            var mark = _session.SetUndoMark(
                Session.MarkVisibility.Invisible, "nx_mcp unite");
            foreach (Body tool in tools)
            {
                try { uf.Modl.UniteBodies(target.Tag, tool.Tag); }
                catch (Exception e) { return ErrJson("unite[UF] failed: " + e.Message); }
            }
            int updErrs = 0;
            try { updErrs = _session.UpdateManager.DoUpdate(mark); }
            catch (Exception eu) { Log("unite update warn: " + eu.Message); }
            if (updErrs != 0) Log("unite update warn: " + updErrs + " failed object(s)");
            // Readback: the target tag survives a UF unite; if NX ever hands
            // back a fresh result body instead, fall back to the first solid
            // body that still has faces (consumed tools read 0) so the
            // registry id keeps pointing at live geometry either way.
            Body result = null;
            try { if (target.GetFaces().Length > 0) result = target; } catch { }
            if (result == null)
            {
                foreach (Body b in _part.Bodies.ToArray())
                {
                    if (!b.IsSolidBody) continue;
                    try { if (b.GetFaces().Length > 0) { result = b; break; } }
                    catch { }
                }
            }
            if (result == null)
                return ErrJson("unite produced no body with faces (boolean likely suppressed)");
            RegisterBody(parts[1], result);
            // tool bodies are consumed by the boolean; drop their stale ids
            foreach (string id in ids)
            {
                string t = id.Trim();
                if (t.Length > 0) _bodies.Remove(t);
            }
            int facesAfter = 0;
            try { facesAfter = result.GetFaces().Length; } catch { }
            return OkJson("body_id", parts[1], "united " + tools.Count +
                " tool body(ies), faces " + facesBefore + "->" + facesAfter);
        }
        catch (Exception e)
        {
            return ErrJson("unite failed: " + e.Message);
        }
    }

    // nx_subtract <target_body_id> <tool_body_ids csv> [keep_tools=1] [keep_target=0]
    // Boolean subtract via UF_MODL_subtract_bodies_with_retained_options.
    // The process-engineering allowance body (毛坯 - 零件 = 余量体):
    // target = stock, tools = the part. keep_tools=1 (default) keeps every
    // tool body alive - the plain UF subtract consumes BOTH sides, and
    // losing the part body to an allowance view would be a nasty surprise;
    // keep_target=0 (default) consumes the stock, which becomes the result
    // body. The result piece registers as a fresh BODY_<n> id; the response
    // carries a volume readback. 2026-11-11.
    private static string Subtract(string[] parts)
    {
        if (parts.Length < 3)
            return ErrJson("usage: nx_subtract <target_body_id> <tool_body_ids csv> [keep_tools=1] [keep_target=0]");
        if (_part == null) return ErrJson("no active part");
        Body target;
        try { target = ResolveBodyStrict(parts[1], "target"); }
        catch (Exception e) { return ErrJson(e.Message); }
        List<Body> tools = new List<Body>();
        string[] ids = parts[2].Split(',');
        foreach (string id in ids)
        {
            string t = id.Trim();
            if (t.Length == 0) continue;
            try { tools.Add(ResolveBodyStrict(t, "tool")); }
            catch (Exception e) { return ErrJson(e.Message); }
        }
        if (tools.Count == 0) return ErrJson("no tool bodies given");
        bool keepTools = true, keepTarget = false;
        for (int i = 3; i < parts.Length; i++)
        {
            if (parts[i] == "keep_tools=0") keepTools = false;
            else if (parts[i] == "keep_tools=1") keepTools = true;
            else if (parts[i] == "keep_target=1") keepTarget = true;
            else if (parts[i] == "keep_target=0") keepTarget = false;
            else return ErrJson("unknown option: " + parts[i] + " (keep_tools=0|1 keep_target=0|1)");
        }
        try
        {
            if (_session == null) _session = Session.GetSession();
            NXOpen.UF.UFSession uf = NXOpen.UF.UFSession.GetUFSession();
            Tag targetTag = target.Tag;
            var mark = _session.SetUndoMark(
                Session.MarkVisibility.Invisible, "nx_mcp subtract");
            Tag cur = target.Tag;
            for (int i = 0; i < tools.Count; i++)
            {
                try
                {
                    Tag frec;
                    // keep_target only on the first call: chained subtracts
                    // consume the previous intermediate result, otherwise
                    // every tool would leave a separate partial piece behind
                    uf.Modl.SubtractBodiesWithRetainedOptions(
                        cur, tools[i].Tag, keepTarget && i == 0, keepTools,
                        out frec);
                    Tag resultBody;
                    uf.Modl.AskFeatBody(frec, out resultBody);
                    if (!resultBody.Equals(Tag.Null)) cur = resultBody;
                }
                catch (Exception e) { return ErrJson("subtract[UF] failed: " + e.Message); }
            }
            int updErrs = 0;
            try { updErrs = _session.UpdateManager.DoUpdate(mark); }
            catch (Exception eu) { Log("subtract update warn: " + eu.Message); }
            if (updErrs != 0) Log("subtract update warn: " + updErrs + " failed object(s)");

            Body result = null;
            try
            {
                foreach (Body b in _part.Bodies.ToArray())
                    if (b.Tag.Equals(cur)) { result = b; break; }
            }
            catch { }
            if (result == null)
                return ErrJson("subtract produced no readable result body");
            int facesAfter = 0;
            try { facesAfter = result.GetFaces().Length; } catch { }
            if (facesAfter == 0)
                return ErrJson("subtract produced an empty result (tool may cover the target completely)");
            _bodyCounter++;
            string rid = "BODY_" + _bodyCounter;
            RegisterBody(rid, result);
            // target consumed unless kept: with keep_target=0 the stock is
            // conceptually gone - drop its id even when NX reuses the tag
            // for the result body (live 2026-11-11: the aliased id made a
            // later unite treat the allowance body as the stock); with
            // keep_target=1 the id stays only if the body really survived.
            bool targetAlive = false;
            if (keepTarget)
            {
                foreach (Body b in _part.Bodies.ToArray())
                    if (b.Tag.Equals(targetTag)) { targetAlive = true; break; }
            }
            if (!targetAlive) _bodies.Remove(parts[1]);
            if (!keepTools)
            {
                foreach (string id in ids)
                {
                    string t = id.Trim();
                    if (t.Length > 0) _bodies.Remove(t);
                }
            }
            double vol = SolidsVolume(new Body[] { result });
            string msg = "subtracted " + tools.Count + " tool body(ies) from " +
                parts[1] + ", result " + rid + " volume=" +
                vol.ToString("R", CultureInfo.InvariantCulture) + " mm3, faces " +
                facesAfter + (keepTools ? " (tools kept)" : " (tools consumed)") +
                (keepTarget ? " (target kept)" : "");
            return OkJson("body_id", rid, msg);
        }
        catch (Exception e)
        {
            return ErrJson("subtract failed: " + e.Message);
        }
    }

    // ---- trim / split body (切料头 / 拆件, process-engineering body surgery)
    // Shared tool resolution: a registered datum plane (PLANE_<n> -> fresh
    // fixed datum plane built from its stored frame, same route as Mirror).
    // Live 2026-11-11 pinned the walls: UF trim REJECTS solid tool bodies
    // ("无法创建工具体"), and UF split with a solid cutter runs in CARVE
    // mode - it silently subtracts the target-inter-tool volume and counts
    // the remainder pieces (a "1 body" answer behind a mutated model; both
    // RetainTool variants behave the same). So both commands take planes
    // only: plane trim = GUI 修剪体, plane split = GUI 拆分体 (no material
    // loss). Solid removal belongs to nx_subtract. Returns null on success,
    // else an error message.
    // ---- slot / groove form features (键槽 / 退刀槽) 2026-11-12 ----------
    // UF_MODL form-feature route (uf_modl_slots.h / uf_modl_grooves.h;
    // .NET UFModl wrappers reflection-probed 2026-11-12: CreateRectSlot /
    // CreateBallSlot / CreateRectGroove / CreateUGroove / CreateBallGroove).
    // The NX12 .NET assembly has NO public SlotBuilder/GrooveBuilder, so UF
    // is the only route. Header semantics + live-pinned (probe
    // work/probe_slot_sem_20261112.py / probe_slot_full_20261112.py):
    //   slot:  location = slot CENTRE point ON the placement face (a point
    //          off the face plane -> UF "不是平的面"); tool_axis points
    //          AWAY from the material (viewing direction) - the slot is
    //          cut INTO the face on the side OPPOSITE tool_axis (axis into
    //          the body = "工具体完全在目标体外"); direction = slot length
    //          direction lying IN the placement face. Plan shape = STADIUM
    //          (full-round ends r=width/2); length = distance BETWEEN the
    //          end-arc centres, the round ends extend BEYOND it (total
    //          plan length = length + width; live volume pin 2026-11-12:
    //          (L*W + pi*(W/2)^2)*depth = (22*8 + pi*16)*4 = 905.061930
    //          six decimals - a "length includes the ends" reading gives
    //          649.09 which is NOT what NX builds); depth = into the
    //          material along -tool_axis. Non-thru form sets
    //          face_t1/face_t2 = NULL. face_li accepts a datum plane; a
    //          fixed datum is absolute, so UF_MODL_active_part must
    //          select the target body first.
    //          2026-11-12 (shift 19): type=u (U-slot, extra cr= corner
    //          radius, 0 < cr < width/2 STRICTLY - cr = width/2 is
    //          rejected by NX with a misleading "half the depth" message,
    //          live-pinned), type=t (T-slot, extra w2= bottom width /
    //          d2= bottom depth; BOTH levels are stadiums along the same
    //          tool-center path P = length - bottom_width, so the neck
    //          opening (total length P + width) is SHORTER than the
    //          bottom cavity (P + bottom_width) - volume pinned to 6
    //          decimals), type=dovetail (extra angle= flank-vs-placement-
    //          face degrees, 0 < angle < 90; the slot WIDENS going down -
    //          female dovetail undercut, walls each tilt (90-angle) from
    //          vertical, conical end faces; volume formula in the live
    //          test). CreateTSlot's .NET wrapper takes Int32 face tags
    //          (wrapper inconsistency, not Tag like its siblings).
    //   groove: face must be UF_cylinder_type / UF_cone_type (extruded-
    //          circle walls are Swept/20 and get rejected - use a revolved
    //          shaft); location's AXIAL component does NOT position the
    //          groove (live: z=30 and z=50 land identically, and the
    //          default anchor drifted 3.0/2.0 across identical calls) -
    //          NX positions grooves via RPO constraints created after the
    //          fact, and UF_MODL_create_rpo_constraints is UGOPENINT
    //          (internal/interactive only). So this tool guarantees exact
    //          dia/width geometry but an NX-chosen axial position; for an
    //          exact axial position use sketch+extrude+nx_subtract.
    // Features are subtractive by nature; volume readback before/after,
    // "no effect" is an explicit error; every failure path rolls the undo
    // mark back (same hygiene as trim/split).

    // Resolves the slot placement: PLANE_<n> -> a datum plane tag (reuses
    // the registered DatumPlane object when alive, else recreates the fixed
    // plane from the stored frame, same as ResolveTrimToolSpec) and the
    // target body (body= option, or the only solid in the part).
    // BODY_<n>:f<i> -> that face tag and its owner body.
    private static string ResolveSlotFace(string spec, string bodyOpt,
        out Tag faceTag, out Body targetBody, out string desc)
    {
        faceTag = Tag.Null;
        targetBody = null;
        desc = "";
        string name = spec.Trim().ToUpperInvariant();
        if (name.StartsWith("PLANE_"))
        {
            PlaneFrame fr;
            if (!_planeFrames.TryGetValue(name, out fr))
            {
                string known = _planeFrames.Count > 0
                    ? " (registered planes: " + string.Join(", ", new List<string>(_planeFrames.Keys).ToArray()) + ")"
                    : " (no datum planes registered in this session)";
                return "unknown plane id: " + spec + " - use a PLANE_<n> from nx_create_datum_plane" + known;
            }
            targetBody = ResolveSlotTargetBody(bodyOpt);
            DatumPlane dp;
            if (_planes.TryGetValue(name, out dp) && dp != null)
            {
                try { if (dp.Tag != Tag.Null) { faceTag = dp.Tag; desc = name; return null; } }
                catch { }
            }
            Point3d org = new Point3d(fr.O[0], fr.O[1], fr.O[2]);
            var m = new Matrix3x3();
            m.Xx = fr.X[0]; m.Xy = fr.X[1]; m.Xz = fr.X[2];
            m.Yx = fr.Y[0]; m.Yy = fr.Y[1]; m.Yz = fr.Y[2];
            m.Zx = fr.Z[0]; m.Zy = fr.Z[1]; m.Zz = fr.Z[2];
            try { faceTag = _part.Datums.CreateFixedDatumPlane(org, m).Tag; }
            catch (Exception e) { return "datum plane re-creation failed: " + e.Message; }
            desc = name;
            return null;
        }
        // BODY_n:f<i>
        string bodyPart = spec, kind = "";
        int ci = name.IndexOf(':');
        if (ci >= 0) { bodyPart = name.Substring(0, ci); kind = name.Substring(ci + 1).Trim(); }
        if (!kind.StartsWith("F") || kind.Length < 2)
            return "placement face must be PLANE_<n> or BODY_<n>:f<i>, got: " + spec;
        int idx;
        if (!int.TryParse(kind.Substring(1), out idx) || idx < 0)
            return "bad face index in '" + spec + "'";
        Body body;
        try { body = ResolveBodyStrict(bodyPart, "placement"); }
        catch (Exception e) { return e.Message; }
        Face[] faces = body.GetFaces();
        if (idx >= faces.Length)
            return "face index out of range: " + idx + " (" + bodyPart + " has " + faces.Length + ")";
        faceTag = faces[idx].Tag;
        targetBody = body;
        desc = bodyPart + ":f" + idx;
        return null;
    }

    private static Body ResolveSlotTargetBody(string bodyOpt)
    {
        if (!string.IsNullOrEmpty(bodyOpt)) return ResolveBodyStrict(bodyOpt, "target");
        Body[] solids = Array.FindAll(_part.Bodies.ToArray(), b => b.IsSolidBody);
        if (solids.Length == 1) return solids[0];
        if (solids.Length == 0) throw new Exception("no solid body in the part to cut");
        throw new Exception("multiple solids in the part - pass body=BODY_n to name the slot target");
    }

    // nx_create_slot <PLANE_n|BODY_n:f<i>> <lx> <ly> <lz> <tax> <tay> <taz>
    //                <dx> <dy> <dz> <width> <depth> <length>
    //                [type=rect|ball|u|t|dovetail] [cr=] [w2=] [d2=]
    //                [angle=] [body=BODY_n]
    // 键槽: slot cut INTO the placement face. location = slot centre on
    // the face; tool_axis = OUT of the material (the slot is cut on the
    // opposite side - live-pinned); direction = slot length direction
    // (e.g. along the shaft axis for a keyway on a tangent datum plane).
    // Plan shape is a stadium (full-round ends r=width/2); length =
    // TOTAL plan length INCLUDING the round ends (tool-center path =
    // length - width; live volume pin: ((L-w)*w + pi*(w/2)^2)*depth).
    // type=ball: width is the ball diameter (depth > ball radius).
    // type=u: U 槽 - cr= corner radius fillets the bottom corners
    // (0 < cr < width/2 strictly; NX rejects cr = width/2).
    // type=t: T 型槽 - w2=/d2= bottom (wider) slot width/depth under the
    // neck (width x depth at the placement face); both levels are
    // stadiums along the shared tool path P = length - bottom_width.
    // type=dovetail: 燕尾槽 - angle= flank vs placement face in degrees
    // (0 < angle < 90); the slot WIDENS going down (undercut, female
    // dovetail); width is the opening at the placement face.
    private static string CreateSlotCmd(string[] parts)
    {
        if (_part == null) return ErrJson("no active part");
        if (parts.Length < 14)
            return ErrJson("usage: nx_create_slot <PLANE_n|BODY_n:f<i>> <lx> <ly> <lz> <tax> <tay> <taz> "
                + "<dx> <dy> <dz> <width> <depth> <length> [type=rect|ball|u|t|dovetail] "
                + "[cr=<corner_radius>] [w2=<bottom_width>] [d2=<bottom_depth>] "
                + "[angle=<deg>] [body=BODY_n]");
        try
        {
            if (_session == null) _session = Session.GetSession();
            NXOpen.UF.UFSession uf = NXOpen.UF.UFSession.GetUFSession();
            string bodyOpt = "", kind = "rect";
            string crOpt = "", w2Opt = "", d2Opt = "", angOpt = "";
            for (int i = 14; i < parts.Length; i++)
            {
                if (parts[i].StartsWith("type="))
                {
                    string tv = parts[i].Substring(5).Trim();
                    if (tv == "rect" || tv == "ball" || tv == "u" || tv == "t" || tv == "dovetail")
                        kind = tv;
                    else
                        return ErrJson("unknown slot type: " + tv + " (rect|ball|u|t|dovetail)");
                }
                else if (parts[i].StartsWith("cr=")) crOpt = parts[i].Substring(3).Trim();
                else if (parts[i].StartsWith("w2=")) w2Opt = parts[i].Substring(3).Trim();
                else if (parts[i].StartsWith("d2=")) d2Opt = parts[i].Substring(3).Trim();
                else if (parts[i].StartsWith("angle=")) angOpt = parts[i].Substring(6).Trim();
                else if (parts[i].StartsWith("body=")) bodyOpt = parts[i].Substring(5).Trim();
                else return ErrJson("unknown option: " + parts[i]
                    + " (type=rect|ball|u|t|dovetail, cr=, w2=, d2=, angle=, body=BODY_n)");
            }
            Tag faceTag; Body targetBody; string faceDesc;
            string ferr = ResolveSlotFace(parts[1], bodyOpt, out faceTag, out targetBody, out faceDesc);
            if (ferr != null) return ErrJson(ferr);

            double[] loc = { D(parts[2]), D(parts[3]), D(parts[4]) };
            // a location off the placement plane dies inside UF with the
            // cryptic "不是平的面" - pre-check against the registered frame
            // (datum plane route only; face route relies on the same UF error)
            PlaneFrame pfr;
            if (faceDesc.IndexOf("PLANE_", StringComparison.Ordinal) == 0 && _planeFrames.TryGetValue(faceDesc, out pfr))
            {
                double dist = (loc[0] - pfr.O[0]) * pfr.Z[0]
                            + (loc[1] - pfr.O[1]) * pfr.Z[1]
                            + (loc[2] - pfr.O[2]) * pfr.Z[2];
                if (Math.Abs(dist) > 0.001)
                    return ErrJson("location is " + V3(Math.Abs(dist))
                        + " mm off the PLANE_" + faceDesc.Substring(6)
                        + " plane - the slot centre must lie ON the placement face");
            }
            double[] tool = { D(parts[5]), D(parts[6]), D(parts[7]) };
            double[] dir = { D(parts[8]), D(parts[9]), D(parts[10]) };
            double width = D(parts[11]), depth = D(parts[12]), length = D(parts[13]);
            if (width <= 0 || depth <= 0 || length <= 0)
                return ErrJson("width/depth/length must be > 0");
            double cornerR = 0, bWidth = 0, bDepth = 0, dovAngle = 0;
            if (kind == "u")
            {
                if (crOpt.Length == 0)
                    return ErrJson("type=u requires cr=<corner radius> (0 < cr < width/2)");
                cornerR = D(crOpt);
                if (cornerR <= 0) return ErrJson("corner radius must be > 0");
                if (cornerR >= width / 2)
                    return ErrJson("corner radius " + V3(cornerR)
                        + " must be strictly less than width/2 (" + V3(width / 2)
                        + ") - NX rejects cr = width/2 (live-pinned 2026-11-12)");
            }
            if (kind == "t")
            {
                if (w2Opt.Length == 0 || d2Opt.Length == 0)
                    return ErrJson("type=t requires w2=<bottom width> and d2=<bottom depth>");
                bWidth = D(w2Opt); bDepth = D(d2Opt);
                if (bWidth <= 0 || bDepth <= 0)
                    return ErrJson("bottom width/depth must be > 0");
                if (bWidth < width)
                    return ErrJson("bottom width " + V3(bWidth) + " < top width "
                        + V3(width) + " - a T-slot is wider at the bottom than"
                        + " the neck at the placement face");
            }
            if (kind == "dovetail")
            {
                if (angOpt.Length == 0)
                    return ErrJson("type=dovetail requires angle=<flank vs face angle in degrees>");
                dovAngle = D(angOpt);
                if (dovAngle <= 0 || dovAngle >= 90)
                    return ErrJson("dovetail angle must be strictly between 0 and 90"
                        + " degrees (flank vs placement face; the slot widens going"
                        + " down - NX rejects vertical flanks)");
            }
            double tLen = Math.Sqrt(tool[0] * tool[0] + tool[1] * tool[1] + tool[2] * tool[2]);
            double dLen = Math.Sqrt(dir[0] * dir[0] + dir[1] * dir[1] + dir[2] * dir[2]);
            if (tLen < 1e-9 || dLen < 1e-9)
                return ErrJson("tool_axis and direction must have non-zero length");
            for (int i = 0; i < 3; i++) { tool[i] /= tLen; dir[i] /= dLen; }
            double dot = tool[0] * dir[0] + tool[1] * dir[1] + tool[2] * dir[2];
            if (Math.Abs(dot) > 0.9999)
                return ErrJson("slot direction is parallel to the tool axis - the length"
                    + " direction must lie in the placement face (perpendicular to tool_axis)");

            double volBefore = SolidsVolume(new Body[] { targetBody });
            var mark = _session.SetUndoMark(
                Session.MarkVisibility.Invisible, "nx_mcp create_slot");
            // fixed datum planes are absolute: the UF form feature needs the
            // active (target) solid selected programmatically
            try { uf.Modl.ActivePart(targetBody.Tag, 0); }
            catch (Exception ea) { Log("active_part warn: " + ea.Message); }
            Tag featTag = Tag.Null;
            string
                w = width.ToString("0.###", CultureInfo.InvariantCulture),
                d = depth.ToString("0.###", CultureInfo.InvariantCulture),
                l = length.ToString("0.###", CultureInfo.InvariantCulture);
            try
            {
                if (kind == "ball")
                    uf.Modl.CreateBallSlot(loc, tool, dir, w, d, l,
                        faceTag, Tag.Null, Tag.Null, out featTag);
                else if (kind == "u")
                    uf.Modl.CreateUSlot(loc, tool, dir, w, d,
                        cornerR.ToString("0.###", CultureInfo.InvariantCulture), l,
                        faceTag, Tag.Null, Tag.Null, out featTag);
                else if (kind == "t")
                    // wrapper inconsistency: this one takes Int32 face tags
                    uf.Modl.CreateTSlot(loc, tool, dir, w, d,
                        bWidth.ToString("0.###", CultureInfo.InvariantCulture),
                        bDepth.ToString("0.###", CultureInfo.InvariantCulture), l,
                        (int)(object)faceTag, 0, 0, out featTag);
                else if (kind == "dovetail")
                    uf.Modl.CreateDoveTailSlot(loc, tool, dir, w, d,
                        dovAngle.ToString("0.###", CultureInfo.InvariantCulture), l,
                        faceTag, Tag.Null, Tag.Null, out featTag);
                else
                    uf.Modl.CreateRectSlot(loc, tool, dir, w, d, l,
                        faceTag, Tag.Null, Tag.Null, out featTag);
            }
            catch (Exception e)
            {
                try { _session.UndoToMark(mark, "nx_mcp create_slot"); } catch { }
                return ErrJson("slot[UF] failed: " + e.Message);
            }
            if (featTag == Tag.Null)
            {
                try { _session.UndoToMark(mark, "nx_mcp create_slot"); } catch { }
                return ErrJson("slot[UF] returned a null feature tag");
            }
            int updErrs = 0;
            try { updErrs = _session.UpdateManager.DoUpdate(mark); }
            catch (Exception eu) { Log("slot update warn: " + eu.Message); }
            if (updErrs != 0) Log("slot update warn: " + updErrs + " failed object(s)");

            // UF Ask*SlotParms readback - what NX actually recorded (the
            // strings may be expression text, echoed raw; best-effort)
            string parms = "";
            try
            {
                if (kind == "u")
                {
                    string pw, pd, pcr, pdist; int pthru;
                    uf.Modl.AskUSlotParms(featTag, 0, out pw, out pd, out pcr, out pdist, out pthru);
                    parms = "w=" + pw + " d=" + pd + " cr=" + pcr + " len=" + pdist;
                }
                else if (kind == "t")
                {
                    string ptw, ptd, pbw, pbd, pdist; int pthru;
                    uf.Modl.AskTSlotParms(featTag, 0, out ptw, out ptd, out pbw, out pbd, out pdist, out pthru);
                    parms = "top_w=" + ptw + " top_d=" + ptd + " bot_w=" + pbw
                        + " bot_d=" + pbd + " len=" + pdist;
                }
                else if (kind == "dovetail")
                {
                    string pw, pd, pang, pdist; int pthru;
                    uf.Modl.AskDovetailSlotParms(featTag, 0, out pw, out pd, out pang, out pdist, out pthru);
                    parms = "w=" + pw + " d=" + pd + " angle=" + pang + " len=" + pdist;
                }
                else if (kind == "ball")
                {
                    string pw, pd, pdist; int pthru;
                    uf.Modl.AskBallSlotParms(featTag, 0, out pw, out pd, out pdist, out pthru);
                    parms = "ball_dia=" + pw + " d=" + pd + " len=" + pdist;
                }
                else
                {
                    string pw, pd, pdist; int pthru;
                    uf.Modl.AskRectSlotParms(featTag, 0, out pw, out pd, out pdist, out pthru);
                    parms = "w=" + pw + " d=" + pd + " len=" + pdist;
                }
            }
            catch (Exception ep) { Log("slot parms readback warn: " + ep.Message); }

            Body result = targetBody;
            try { if (result.GetFaces().Length == 0) result = null; } catch { result = null; }
            if (result == null)
                return ErrJson("slot target body unreadable after creation");
            double volAfter = SolidsVolume(new Body[] { result });
            if (Math.Abs(volAfter - volBefore) <= Math.Max(1e-6, volBefore * 1e-9))
            {
                try { _session.UndoToMark(mark, "nx_mcp create_slot"); } catch { }
                return ErrJson("slot had no effect (volume unchanged) - the slot lies"
                    + " outside the material: check location is ON the placement face"
                    + " and tool_axis points AWAY from the body (live-pinned: the slot"
                    + " is cut on the side opposite tool_axis) (face=" + faceDesc + ")");
            }
            string fjid = "";
            try
            {
                var fo = NXOpen.Utilities.NXObjectManager.Get(featTag)
                    as NXOpen.Features.Feature;
                if (fo != null) fjid = fo.JournalIdentifier ?? "";
            }
            catch (Exception ef) { Log("feature jid warn: " + ef.Message); }
            return OkJson("body_id", BodyIdOf(result),
                "slot created on " + faceDesc + " (" + kind + ")"
                + ", volume " + V3(volBefore) + "->" + V3(volAfter) + " mm3"
                + (parms.Length > 0 ? ", parms " + parms : "")
                + ", feature_tag " + featTag
                + (fjid.Length > 0 ? ", feature_jid " + fjid : ""));
        }
        catch (Exception e)
        {
            return ErrJson("create_slot failed: " + e.Message);
        }
    }

    // nx_create_groove <BODY_n:f<i>> <lx> <ly> <lz> <dx> <dy> <dz> <diame> <width>
    // 退刀槽 (relief/undercut groove) on a face of revolution: face must be
    // a cylinder/cone (uf_modl_grooves.h; extruded-circle walls are
    // Swept/20 - use a revolved shaft); location = point on the rotation
    // axis; direction = axis direction; diame = groove bottom diameter;
    // width = axial width. GEOMETRY (dia/width) is exact; the AXIAL
    // POSITION is NX's default anchor - the location's axial component is
    // ignored by NX12 UF (live-pinned, see block comment above). For an
    // exact position: sketch the groove profile + extrude + nx_subtract.
    private static string CreateGrooveCmd(string[] parts)
    {
        if (_part == null) return ErrJson("no active part");
        if (parts.Length < 10)
            return ErrJson("usage: nx_create_groove <BODY_n:f<i>> <lx> <ly> <lz> <dx> <dy> <dz> <diame> <width>");
        try
        {
            if (_session == null) _session = Session.GetSession();
            NXOpen.UF.UFSession uf = NXOpen.UF.UFSession.GetUFSession();
            string bodyPart = parts[1].Trim();
            int ci = bodyPart.IndexOf(':');
            if (ci < 0)
                return ErrJson("placement face must be BODY_<n>:f<i>, got: " + parts[1]);
            Body targetBody;
            try { targetBody = ResolveBodyStrict(bodyPart.Substring(0, ci), "placement"); }
            catch (Exception e) { return ErrJson(e.Message); }
            int fidx;
            string ftoken = bodyPart.Substring(ci + 1).Trim();
            if (ftoken.Length > 0 && (ftoken[0] == 'f' || ftoken[0] == 'F'))
                ftoken = ftoken.Substring(1);
            if (!int.TryParse(ftoken, out fidx) || fidx < 0)
                return ErrJson("bad face index in '" + parts[1] + "'");
            Face[] faces = targetBody.GetFaces();
            if (fidx >= faces.Length)
                return ErrJson("face index out of range: " + fidx + " (" + bodyPart.Substring(0, ci)
                    + " has " + faces.Length + ")");
            Tag faceTag = faces[fidx].Tag;
            // the placement face must be a face of revolution
            try
            {
                int ftype; double[] fP = new double[3], fD = new double[3], fB = new double[6];
                double fR, fRD;
                uf.Modl.AskFaceData(faceTag, out ftype, fP, fD, fB, out fR, out fRD, out fNorm_dummy);
                if (ftype != 16 && ftype != 17)
                    return ErrJson("groove placement face must be a cylinder(16)/cone(17),"
                        + " face " + bodyPart + " is type " + ftype);
            }
            catch (Exception ev) { return ErrJson("groove face check failed: " + ev.Message); }

            double[] loc = { D(parts[2]), D(parts[3]), D(parts[4]) };
            double[] dir = { D(parts[5]), D(parts[6]), D(parts[7]) };
            double diame = D(parts[8]), width = D(parts[9]);
            if (diame <= 0 || width <= 0)
                return ErrJson("diame/width must be > 0");
            double dLen = Math.Sqrt(dir[0] * dir[0] + dir[1] * dir[1] + dir[2] * dir[2]);
            if (dLen < 1e-9) return ErrJson("direction must have non-zero length");
            for (int i = 0; i < 3; i++) dir[i] /= dLen;

            double volBefore = SolidsVolume(new Body[] { targetBody });
            var mark = _session.SetUndoMark(
                Session.MarkVisibility.Invisible, "nx_mcp create_groove");
            try { uf.Modl.ActivePart(targetBody.Tag, 0); }
            catch (Exception ea) { Log("active_part warn: " + ea.Message); }
            Tag featTag = Tag.Null;
            try
            {
                uf.Modl.CreateRectGroove(loc, dir,
                    diame.ToString("0.###", CultureInfo.InvariantCulture),
                    width.ToString("0.###", CultureInfo.InvariantCulture),
                    faceTag, out featTag);
            }
            catch (Exception e)
            {
                try { _session.UndoToMark(mark, "nx_mcp create_groove"); } catch { }
                return ErrJson("groove[UF] failed: " + e.Message);
            }
            if (featTag == Tag.Null)
            {
                try { _session.UndoToMark(mark, "nx_mcp create_groove"); } catch { }
                return ErrJson("groove[UF] returned a null feature tag");
            }
            int updErrs = 0;
            try { updErrs = _session.UpdateManager.DoUpdate(mark); }
            catch (Exception eu) { Log("groove update warn: " + eu.Message); }
            if (updErrs != 0) Log("groove update warn: " + updErrs + " failed object(s)");

            double volAfter = SolidsVolume(new Body[] { targetBody });
            if (Math.Abs(volAfter - volBefore) <= Math.Max(1e-6, volBefore * 1e-9))
            {
                try { _session.UndoToMark(mark, "nx_mcp create_groove"); } catch { }
                return ErrJson("groove had no effect (volume unchanged) - check that"
                    + " location sits on the face's rotation axis and diame is smaller"
                    + " than the face diameter (face=:f" + fidx + ")");
            }
            return OkJson("body_id", BodyIdOf(targetBody),
                "groove created on " + bodyPart
                + ", volume " + V3(volBefore) + "->" + V3(volAfter) + " mm3"
                + ", feature_tag " + featTag);
        }
        catch (Exception e)
        {
            return ErrJson("create_groove failed: " + e.Message);
        }
    }

    private static int fNorm_dummy;

    // nx_probe_viewcurves <view_id>  (2026-11-12 shift 20, diagnostic,
    // not exposed to MCP) — enumerate the VIEW MEMBER CURVES (the §8
    // hole-table retest path opened by the J2 journal discovery:
    // DraftingBodies -> DraftingCurves). Reports per-curve: index, UF
    // type, SolidEdgeType-ish kind, circumference/length, endpoints,
    // arc center/radius when derivable - everything the hole-table
    // SelectedObjects attempt needs. Pairs with UF_DRAW_ask_view_geometry
    // fallback if the .NET chain comes up empty.
    private static string ProbeViewCurves(string[] parts)
    {
        if (_part == null) return ErrJson("no active part");
        if (parts.Length < 2)
            return ErrJson("usage: nx_probe_viewcurves <view_id>");
        try
        {
            if (_session == null) _session = Session.GetSession();
            DrawingSheet sheet;
            DraftingView view = ResolveViewStrict(parts[1].Trim(),
                out sheet);
            var sb = new StringBuilder();
            sb.Append("{\"ok\":true,\"view\":\"").Append(Esc(view.Name))
              .Append("\",\"bodies\":[");
            int nb = 0;
            int ncurves = 0;
            try
            {
                foreach (NXOpen.Drawings.DraftingBody db in view.DraftingBodies)
                {
                    if (nb > 0) sb.Append(',');
                    sb.Append("{\"body\":").Append(nb)
                      .Append(",\"curves\":[");
                    int nc = 0;
                    try
                    {
                        foreach (NXOpen.Drawings.DraftingCurve dc
                            in db.DraftingCurves)
                        {
                            if (nc > 0) sb.Append(',');
                            sb.Append("{\"i\":").Append(nc);
                            try { sb.Append(",\"type\":\"")
                                    .Append(Esc(dc.GetType().Name)).Append('"'); }
                            catch { }
                            try { sb.Append(",\"jid\":\"")
                                    .Append(Esc(dc.JournalIdentifier)).Append('"'); }
                            catch { }
                            try { sb.Append(",\"name\":\"")
                                    .Append(Esc(dc.Name)).Append('"'); }
                            catch { }
                            try { sb.Append(",\"blanked\":")
                                    .Append(dc.IsBlanked ? "true" : "false"); }
                            catch { }
                            sb.Append('}');
                            nc++;
                        }
                    }
                    catch (Exception ec) { Log("drafting curve warn: " + ec.Message); }
                    sb.Append("],\"n\":").Append(nc).Append('}');
                    ncurves += nc;
                    nb++;
                }
            }
            catch (Exception eb) { Log("drafting body warn: " + eb.Message); }
            sb.Append("],\"n_bodies\":").Append(nb)
              .Append(",\"n_curves\":").Append(ncurves).Append('}');
            return sb.ToString();
        }
        catch (Exception e)
        {
            return ErrJson("probe_viewcurves failed: " + e.Message);
        }
    }

    // Model-space sample points embedded in a DraftingCurve JournalIdentifier
    // ("... {(x,y,z)(x,y,z)(x,y,z)}" - live-established 2026-11-12: the jid
    // is the only geometry source a member curve exposes on NX12 .NET).
    private static List<double[]> JidSamplePoints(string jid)
    {
        var pts = new List<double[]>();
        if (string.IsNullOrEmpty(jid)) return pts;
        var rx = new System.Text.RegularExpressions.Regex(
            "\\(([-0-9.eE+]+),([-0-9.eE+]+),([-0-9.eE+]+)\\)");
        foreach (System.Text.RegularExpressions.Match m in rx.Matches(jid))
        {
            try
            {
                pts.Add(new double[] {
                    D(m.Groups[1].Value.Replace(",", ".")),
                    D(m.Groups[2].Value.Replace(",", ".")),
                    D(m.Groups[3].Value.Replace(",", ".")) });
            }
            catch { }
        }
        return pts;
    }

    // One view member curve: its tag (UF bbox works on it) + the jid model
    // sample points (the model geometry source).
    private class MemberCurve
    {
        public Tag Tag;
        public List<double[]> Pts;
        public string Jid;
    }

    private static List<MemberCurve> CollectMemberCurves(DraftingView view)
    {
        var list = new List<MemberCurve>();
        foreach (NXOpen.Drawings.DraftingBody db in view.DraftingBodies)
        {
            foreach (NXOpen.Drawings.DraftingCurve dc in db.DraftingCurves)
            {
                string jid = "";
                try { jid = dc.JournalIdentifier ?? ""; } catch { }
                List<double[]> pts = JidSamplePoints(jid);
                if (pts.Count == 0) continue;
                list.Add(new MemberCurve { Tag = dc.Tag, Pts = pts, Jid = jid });
            }
        }
        return list;
    }

    // nx_probe_leader <note_x> <note_y> <view_id> <curve_tag> [view|null]
    //   [anchor_x anchor_y]
    // (2026-11-13 shift 24, diagnostic, not exposed to MCP) - can a NOTE
    // LEADER attach to a SHEET CURVE (the drawn thread rep lines, nx_draw_line
    // output)? The existing leader recipe (nx_create_note lv/lb/le) attaches
    // to MODEL edges via ld.Leader.SetValue(edge, view, modelPoint); the
    // thread rep target is a sheet curve whose geometry lives in SHEET
    // coordinates. Two variants probed: SetValue(curve, parentView, mid) and
    // SetValue(curve, null, mid); the note is committed either way so the
    // PDF shows whether the leader + arrowhead actually render.
    // 2026-11-14 shift 25: arc-aware - the anchor comes from
    // SheetCurveAnchor (line midpoint OR arc mid-span via AskArcData), and
    // optional anchor_x/anchor_y OVERRIDE the computed anchor so a probe
    // can test an arbitrary point on the curve (e.g. an arc quarter point).
    private static string ProbeLeader(string[] parts)
    {
        if (_part == null) return ErrJson("no active part");
        if (parts.Length < 5)
            return ErrJson("usage: nx_probe_leader <note_x> <note_y>"
                + " <view_id> <curve_tag> [view|null] [anchor_x anchor_y]");
        try
        {
            double nx = D(parts[1]), ny = D(parts[2]);
            DrawingSheet sheet;
            DraftingView view = ResolveViewAnySheet(parts[3], out sheet);
            int curveTagVal;
            if (!int.TryParse(parts[4].Trim(), out curveTagVal) || curveTagVal <= 0)
                return ErrJson("curve tag is not a number: '" + parts[4] + "'");
            Tag curveTag = (Tag)curveTagVal;
            string variant = parts.Length > 5 ? parts[5].Trim() : "view";
            NXOpen.TaggedObject coRaw = NXOpen.Utilities.NXObjectManager.Get(curveTag);
            NXOpen.DisplayableObject co = coRaw as NXOpen.DisplayableObject;
            if (co == null)
                return ErrJson("tag " + parts[4] + " is not a displayable"
                    + " object (" + (coRaw != null ? coRaw.GetType().Name : "null")
                    + ")");
            if (co == null)
                return ErrJson("no object for tag " + parts[4]
                    + " (stale session tag?)");
            string akind;
            double[] mid = SheetCurveAnchor(curveTag, out akind);
            if (mid == null)
                return ErrJson("curve tag is not a sheet line or arc"
                    + " (SheetCurveAnchor found neither)");
            if (parts.Length >= 8)
            {
                mid = new double[] { D(parts[6]), D(parts[7]), 0.0 };
                akind = akind + "+override";
            }
            NXOpen.Annotations.LeaderData ld = _part.Annotations.CreateLeaderData();
            try
            {
                if (variant == "null")
                    ld.Leader.SetValue(co, null,
                        new Point3d(mid[0], mid[1], mid[2]));
                else
                    ld.Leader.SetValue(co, view,
                        new Point3d(mid[0], mid[1], mid[2]));
            }
            catch (Exception ev)
            {
                return ErrJson("LeaderData.Leader.SetValue(" + variant
                    + " view) rejected the sheet curve " + parts[4] + ": "
                    + ev.Message);
            }
            ld.Arrowhead = NXOpen.Annotations.LeaderData.ArrowheadType.FilledArrow;
            ld.TerminatorType = NXOpen.Annotations.LeaderData.LeaderType.Plain;
            ld.StubSide = NXOpen.Annotations.LeaderSide.Inferred;
            NXOpen.Annotations.DraftingNoteBuilder nb =
                _part.Annotations.CreateDraftingNoteBuilder(null);
            try
            {
                nb.Text.TextBlock.SetText(new string[] { "LEADER_PROBE" });
                nb.Origin.OriginPoint = new Point3d(nx, ny, 0.0);
                nb.Origin.Anchor =
                    NXOpen.Annotations.OriginBuilder.AlignmentPosition.TopLeft;
                nb.Leader.Leaders.Append(ld);
                NXObject annObj = nb.Commit();
                string jid = "";
                try { jid = annObj.JournalIdentifier ?? ""; } catch { }
                return "{\"ok\":true,\"note_tag\":" + annObj.Tag
                    + ",\"note_jid\":\"" + Esc(jid)
                    + "\",\"leader_mid\":[" + V3(mid[0]) + "," + V3(mid[1])
                    + "],\"anchor_kind\":\"" + Esc(akind)
                    + "\",\"variant\":\"" + Esc(variant)
                    + "\",\"result\":\"probe note with sheet-curve leader"
                    + " committed\"}";
            }
            finally { try { nb.Destroy(); } catch { } }
        }
        catch (Exception e)
        {
            return ErrJson("probe_leader failed: " + e.Message);
        }
    }

    // nx_probe_viewmap <view_id>  (2026-11-13 shift 21, diagnostic, not
    // exposed to MCP) - dump the DraftingView projection primitives (Scale /
    // Matrix / Origin / AbsoluteOrigin / DrawingReferencePoint) plus, per
    // member curve, the jid model sample points AND the UF bounding box.
    // Pairing the two establishes the model->sheet mapping convention that
    // nx_draw_thread verifies at runtime (work/probe_thread_20261113/).
    private static string ProbeViewMap(string[] parts)
    {
        if (_part == null) return ErrJson("no active part");
        if (parts.Length < 2)
            return ErrJson("usage: nx_probe_viewmap <view_id>");
        try
        {
            if (_session == null) _session = Session.GetSession();
            DrawingSheet sheet;
            DraftingView view = ResolveViewStrict(parts[1].Trim(), out sheet);
            var sb = new StringBuilder();
            sb.Append("{\"ok\":true,\"view\":\"").Append(Esc(view.Name)).Append('"');
            try { sb.Append(",\"scale\":").Append(V3(view.Scale)); }
            catch (Exception e) { sb.Append(",\"scale_err\":\"").Append(Esc(e.Message)).Append('"'); }
            try
            {
                Tag expTag;
                double ufScale;
                NXOpen.UF.UFSession.GetUFSession().Draw.AskViewScale(
                    view.Tag, out expTag, out ufScale);
                sb.Append(",\"uf_scale\":").Append(V3(ufScale));
            }
            catch (Exception e) { sb.Append(",\"uf_scale_err\":\"").Append(Esc(e.Message)).Append('"'); }
            try
            {
                NXOpen.Matrix3x3 m = view.Matrix;
                sb.Append(",\"matrix\":[")
                  .Append(V3(m.Xx)).Append(',').Append(V3(m.Xy)).Append(',').Append(V3(m.Xz)).Append(',')
                  .Append(V3(m.Yx)).Append(',').Append(V3(m.Yy)).Append(',').Append(V3(m.Yz)).Append(',')
                  .Append(V3(m.Zx)).Append(',').Append(V3(m.Zy)).Append(',').Append(V3(m.Zz)).Append(']');
            }
            catch (Exception e) { sb.Append(",\"matrix_err\":\"").Append(Esc(e.Message)).Append('"'); }
            try
            {
                Point3d o = view.Origin;
                sb.Append(",\"origin\":[").Append(V3(o.X)).Append(',').Append(V3(o.Y)).Append(']');
            }
            catch (Exception e) { sb.Append(",\"origin_err\":\"").Append(Esc(e.Message)).Append('"'); }
            try
            {
                Point3d o = view.AbsoluteOrigin;
                sb.Append(",\"abs_origin\":[").Append(V3(o.X)).Append(',').Append(V3(o.Y)).Append(',').Append(V3(o.Z)).Append(']');
            }
            catch (Exception e) { sb.Append(",\"abs_origin_err\":\"").Append(Esc(e.Message)).Append('"'); }
            try
            {
                Point3d o = view.GetDrawingReferencePoint();
                sb.Append(",\"drawing_ref\":[").Append(V3(o.X)).Append(',').Append(V3(o.Y)).Append(']');
            }
            catch (Exception e) { sb.Append(",\"drawing_ref_err\":\"").Append(Esc(e.Message)).Append('"'); }
            try
            {
                double[] borders = new double[4];
                NXOpen.UF.UFSession.GetUFSession().Draw.AskViewBorders(
                    view.Tag, borders);
                sb.Append(",\"border\":[").Append(V3(borders[0])).Append(',')
                  .Append(V3(borders[1])).Append(',').Append(V3(borders[2]))
                  .Append(',').Append(V3(borders[3])).Append(']');
            }
            catch (Exception e) { sb.Append(",\"border_err\":\"").Append(Esc(e.Message)).Append('"'); }
            try
            {
                Tag anchorTag;
                NXOpen.UF.UFSession.GetUFSession().Draw.AskViewAnchor(
                    view.Tag, out anchorTag);
                if (anchorTag != Tag.Null)
                {
                    var ap = NXOpen.Utilities.NXObjectManager.Get(anchorTag)
                        as NXOpen.Point;
                    if (ap != null)
                        sb.Append(",\"anchor\":[").Append(V3(ap.Coordinates.X))
                          .Append(',').Append(V3(ap.Coordinates.Y)).Append(',')
                          .Append(V3(ap.Coordinates.Z)).Append(']');
                    else
                        sb.Append(",\"anchor\":\"tag ").Append(anchorTag)
                          .Append(" (not a point)\"");
                }
                else
                    sb.Append(",\"anchor\":null");
            }
            catch (Exception e) { sb.Append(",\"anchor_err\":\"").Append(Esc(e.Message)).Append('"'); }
            sb.Append(",\"curves\":[");
            int nc = 0;
            try
            {
                NXOpen.UF.UFSession uf = NXOpen.UF.UFSession.GetUFSession();
                foreach (MemberCurve mc in CollectMemberCurves(view))
                {
                    if (nc > 0) sb.Append(',');
                    sb.Append("{\"i\":").Append(nc)
                      .Append(",\"pts\":[");
                    for (int k = 0; k < mc.Pts.Count; k++)
                    {
                        if (k > 0) sb.Append(',');
                        sb.Append('[').Append(V3(mc.Pts[k][0])).Append(',')
                          .Append(V3(mc.Pts[k][1])).Append(',')
                          .Append(V3(mc.Pts[k][2])).Append(']');
                    }
                    sb.Append("],\"bbox\":");
                    try
                    {
                        double[] bb = new double[6];
                        uf.Modl.AskBoundingBox(mc.Tag, bb);
                        sb.Append('[');
                        for (int k = 0; k < 6; k++)
                        {
                            if (k > 0) sb.Append(',');
                            sb.Append(V3(bb[k]));
                        }
                        sb.Append(']');
                    }
                    catch (Exception eb2) { sb.Append("\"err:").Append(Esc(eb2.Message)).Append('"'); }
                    sb.Append('}');
                    nc++;
                }
            }
            catch (Exception ec) { Log("viewmap curve warn: " + ec.Message); }
            sb.Append("],\"n_curves\":").Append(nc).Append('}');
            return sb.ToString();
        }
        catch (Exception e)
        {
            return ErrJson("probe_viewmap failed: " + e.Message);
        }
    }

    // Model->sheet mapping for a drafting view, live-pinned 2026-11-13
    // (work/probe_thread_20261113, PDF-measured ground truth on 3 parts x
    // 2 scales):
    //   sheet = DrawingReferencePoint + Scale * Mt * (p - A)
    // - Scale: UF_DRAW_ask_view_scale (TRUE scale; the .NET view.Scale
    //   property LIES on NX12 builder views - reported 0.7387 for a 1:1
    //   view; UF route returns 1.0 / 2.0 correctly).
    // - Mt: the matrix TRANSPOSE - columns are the sheet x/y axes in model
    //   coords (front view matrix rows (1,0,0|0,0,-1|0,1,0): sheet_y = +z
    //   only via the transposed row (0,0,1), PDF-measured z=0..80 -> y
    //   10..90... measured y = 30 + (z-40)).
    // - A: the model point that lands on the DrawingReferencePoint. For
    //   builder/projected views it is the view ANCHOR (UF_DRAW_ask_view_
    //   anchor, = the AlignmentPoint = bbox centre the creator used); for
    //   base views (anchor null) it is AbsoluteOrigin (= model bbox centre,
    //   verified on centred + offset parts at 1:1 and 2:1). NB view.Origin /
    //   view.AbsoluteOrigin take arbitrary values on projected views.
    // The candidate list is verified at runtime against the view border
    // (UF_DRAW_ask_view_borders = tight content box + fixed 6.35 mm sheet
    // margin): every member curve's mapped jid sample points must land
    // inside the border and cover at least half of its extent. A wrong
    // anchor/rotation lands far outside and is rejected.
    private class ViewMap
    {
        public string Name;
        public double Dx, Dy, S;            // DrawingRef (sheet) + true scale
        public double A0, A1, A2;           // model anchor point
        public double V0, V1, V2;           // view direction (matrix row 2)
        public double R00, R01, R02, R10, R11, R12;
        public void Map(double[] p, out double x, out double y)
        {
            double rx = p[0] - A0, ry = p[1] - A1, rz = p[2] - A2;
            x = Dx + S * (R00 * rx + R01 * ry + R02 * rz);
            y = Dy + S * (R10 * rx + R11 * ry + R12 * rz);
        }
    }

    private static ViewMap ViewMapResolve(DraftingView view,
        List<MemberCurve> curves)
    {
        double s = 1.0;
        try
        {
            Tag expTag;
            double ufScale;
            NXOpen.UF.UFSession.GetUFSession().Draw.AskViewScale(
                view.Tag, out expTag, out ufScale);
            if (ufScale > 0.0) s = ufScale;
        }
        catch
        {
            try { s = view.Scale; } catch { }
        }
        if (s <= 0.0) s = 1.0;
        NXOpen.Matrix3x3 m;
        try { m = view.Matrix; }
        catch { throw new Exception("view matrix unavailable: view has no content (empty view?)"); }
        double[][] rots = new double[][]
        {
            // rows = the view's sheet x/y axes in model coords (same
            // convention as the WCS matrix work; PDF-measured 2026-11-13:
            // a below-parent first-angle projection renders sheet_y = -z,
            // exactly matrix row 1). Transpose kept as a fallback candidate
            // for robustness - the border verifier picks the first pass.
            new double[] { m.Xx, m.Xy, m.Xz, m.Yx, m.Yy, m.Yz },
            new double[] { m.Xx, m.Yx, m.Zx, m.Xy, m.Yy, m.Zy },
        };
        string[] rotNames = { "M", "Mt" };
        List<double[]> anchors = new List<double[]>();
        List<string> anchorNames = new List<string>();
        try
        {
            Tag anchorTag;
            NXOpen.UF.UFSession.GetUFSession().Draw.AskViewAnchor(
                view.Tag, out anchorTag);
            if (anchorTag != Tag.Null)
            {
                var ap = NXOpen.Utilities.NXObjectManager.Get(anchorTag)
                    as NXOpen.Point;
                if (ap != null)
                {
                    anchors.Add(new double[] { ap.Coordinates.X,
                        ap.Coordinates.Y, ap.Coordinates.Z });
                    anchorNames.Add("Anchor");
                }
            }
        }
        catch { }
        try
        {
            Point3d o = view.AbsoluteOrigin;
            anchors.Add(new double[] { o.X, o.Y, o.Z });
            anchorNames.Add("AbsoluteOrigin");
        }
        catch { }
        double drx = 0.0, dry = 0.0;
        bool haveDr = false;
        try
        {
            Point3d o = view.GetDrawingReferencePoint();
            drx = o.X; dry = o.Y; haveDr = true;
        }
        catch { }
        if (!haveDr)
            throw new Exception("drawing reference point unavailable");
        // ground truth in sheet space: the view border rect (UF_DRAW_ask_
        // view_borders) - the tight box around everything the view renders.
        // NOTE: UF_MODL_ask_bounding_box on a member curve returns the MODEL
        // space bbox (live-probed 2026-11-13), useless for sheet verification.
        double[] border = null;
        try
        {
            border = new double[4];
            NXOpen.UF.UFSession.GetUFSession().Draw.AskViewBorders(
                view.Tag, border);
        }
        catch { border = null; }
        if (border == null)
            throw new Exception("view borders unavailable - cannot verify the"
                + " model->sheet mapping (update the sheet first)");
        if (curves.Count == 0)
            throw new Exception("no member curve points collected");
        NXOpen.UF.UFSession uf = NXOpen.UF.UFSession.GetUFSession();
        foreach (double[] rot in rots)
        {
            for (int ia = 0; ia < anchors.Count; ia++)
            {
                ViewMap vm = new ViewMap
                {
                    Name = anchorNames[ia] + "|" + rotNames[Array.IndexOf(rots, rot)],
                    Dx = drx, Dy = dry, S = s,
                    A0 = anchors[ia][0], A1 = anchors[ia][1], A2 = anchors[ia][2],
                    V0 = m.Zx, V1 = m.Zy, V2 = m.Zz,
                    R00 = rot[0], R01 = rot[1], R02 = rot[2],
                    R10 = rot[3], R11 = rot[4], R12 = rot[5],
                };
                // every mapped sample point must land inside the view border
                // (+1 mm slack) AND the mapped extent must cover most of the
                // border (a collapsed/wrong-scale mapping cannot fake that)
                bool allInside = true;
                double mmnX = double.MaxValue, mmnY = double.MaxValue;
                double mmxX = -double.MaxValue, mmxY = -double.MaxValue;
                foreach (MemberCurve mc in curves)
                {
                    foreach (double[] p in mc.Pts)
                    {
                        double mx, my;
                        vm.Map(p, out mx, out my);
                        mmnX = Math.Min(mmnX, mx); mmnY = Math.Min(mmnY, my);
                        mmxX = Math.Max(mmxX, mx); mmxY = Math.Max(mmxY, my);
                        if (mx < border[0] - 1.0 || mx > border[2] + 1.0
                            || my < border[1] - 1.0 || my > border[3] + 1.0)
                        {
                            allInside = false;
                            break;
                        }
                    }
                    if (!allInside) break;
                }
                if (!allInside) continue;
                // degenerate-mapping guard only: the border may legitimately
                // exceed the jid-point content (labels, non-jid curves), so
                // require just a fifth of the border extent and 2 mm minimum
                double bw = border[2] - border[0], bh = border[3] - border[1];
                double mw = mmxX - mmnX, mh = mmxY - mmnY;
                if ((mw < 0.2 * bw && mh < 0.2 * bh)
                    || (mw < 2.0 && mh < 2.0)) continue;
                return vm;
            }
        }
        return null;
    }

    // 3-point circle fit in 3D: plane basis from the sample points, 2D fit,
    // map the centre back. Returns {cx,cy,cz,r,nx,ny,nz} (unit plane normal,
    // sign arbitrary) or null when the points are (near) collinear.
    private static double[] FitCircle3(double[] p0, double[] p1, double[] p2)
    {
        double[] v1 = Sub3(p1, p0), v2 = Sub3(p2, p0);
        double[] n = Cross3(v1, v2);
        double nlen = Len3(n);
        double l1 = Len3(v1), l2 = Len3(v2);
        if (nlen < 1e-9 * Math.Max(l1 * l2, 1e-12)) return null;
        double[] e1 = Scale3(v1, 1.0 / l1);
        double[] e2 = Scale3(Cross3(n, e1), 1.0 / nlen);
        // 2D coords of the three points in the (e1, e2) plane basis
        double[] us = new double[3], vs = new double[3];
        double[][] pp = { p0, p1, p2 };
        for (int k = 0; k < 3; k++)
        {
            double[] rel = Sub3(pp[k], p0);
            us[k] = Dot3(rel, e1);
            vs[k] = Dot3(rel, e2);
        }
        double d2 = 2.0 * (us[0] * (vs[1] - vs[2]) + us[1] * (vs[2] - vs[0])
            + us[2] * (vs[0] - vs[1]));
        if (Math.Abs(d2) < 1e-9) return null;
        double a0 = us[0] * us[0] + vs[0] * vs[0];
        double a1 = us[1] * us[1] + vs[1] * vs[1];
        double a2 = us[2] * us[2] + vs[2] * vs[2];
        double cu = (a0 * (vs[1] - vs[2]) + a1 * (vs[2] - vs[0])
            + a2 * (vs[0] - vs[1])) / d2;
        double cv = (a0 * (us[2] - us[1]) + a1 * (us[0] - us[2])
            + a2 * (us[1] - us[0])) / d2;
        double rad = Math.Sqrt((us[0] - cu) * (us[0] - cu)
            + (vs[0] - cv) * (vs[0] - cv));
        if (rad < 1e-6) return null;
        double[] cx = new double[3];
        for (int k = 0; k < 3; k++)
            cx[k] = p0[k] + cu * e1[k] + cv * e2[k];
        double[] nn = Scale3(n, 1.0 / nlen);
        return new double[] { cx[0], cx[1], cx[2], rad, nn[0], nn[1], nn[2] };
    }

    private static double[] Sub3(double[] a, double[] b)
    {
        return new double[] { a[0] - b[0], a[1] - b[1], a[2] - b[2] };
    }
    private static double[] Cross3(double[] a, double[] b)
    {
        return new double[] { a[1] * b[2] - a[2] * b[1],
                              a[2] * b[0] - a[0] * b[2],
                              a[0] * b[1] - a[1] * b[0] };
    }
    private static double[] Scale3(double[] a, double f)
    {
        return new double[] { a[0] * f, a[1] * f, a[2] * f };
    }

    // nx_draw_thread <view> major=<d> minor=<d> len=<L> from=x,y,z
    //                [internal] [gap=ne|nw|se|sw] [chamfer=<c>]
    // (2026-11-13 shift 21 - §9 J2 conclusion landing: the drawing-side
    // pseudo thread representation per GB/T 4459.1. The NX12 model-side
    // symbolic thread is dead twice over - UF SymbThreadData marshal is
    // broken and the GUI dialog writes no journal - but a thread is also
    // just drawing curves on top of the view: side view = two thin minor/
    // major lines + one thick thread-end line, end view = a 3/4 thin arc.
    // The cylinder is auto-identified among the view's member curves via
    // the jid sample points: a parallel silhouette pair separated by the
    // match diameter (external: major, internal: the drilled minor), or a
    // circle of that radius. Everything drawn is a plain sheet curve, so no
    // thread feature is needed on the model.)
    // 2026-11-13 shift 23: taper=<r|1:16> for tapered pipe threads (R/Rc,
    // GB/T 4459.1 锥画法). major=/minor= are the diameters AT the from= end
    // (the large end for standard R/Rc); the thin root lines converge along
    // the thread (parallel to the cone generator) and the thread-end line
    // spans the crest cross-section AT the end station. The end view is
    // unchanged (GB: the 3/4 arc goes at the large end, which is exactly
    // the od at from=). blind= + taper= rejected (no settled drill-bottom
    // convention for tapered tap holes). Matching is untouched: a cylindrical
    // blank model (the common simplification) matches exactly as before.
    // 2026-11-13 shift 24: taper-aware matching for a TRUE conical blank.
    // On a cone the silhouette anchors sit at r(t) = md/2 - taper*t/2, so
    // the cylinder anchor equality fails; the single route grows a cone
    // branch that inverts the anchor station from the radius,
    //   tS = (md - 2*perp) / taper,
    // and cross-checks it against the projected station |proj| (an anchor
    // not lying on this cone cannot satisfy both - the radius profile and
    // the axis projection are independent measurements). The response
    // echoes "match_route" (cyl-pair / cyl-sil / cone-sil) so callers can
    // pin which route fired.
    private static string DrawThreadCmd(string[] parts)
    {
        if (_part == null) return ErrJson("no active part");
            if (parts.Length < 2)
                return ErrJson("usage: nx_draw_thread <view> major=<d> minor=<d>"
                    + " len=<L> from=x,y,z [internal] [gap=ne|nw|se|sw] [chamfer=<c>]"
                    + " [taper=<r|1:16>] [blind=1 drill=<D>]"
                    + " [label=<text> lx=<x> ly=<y> [lfont=<font>] [llead=1]]");
        try
        {
            if (_session == null) _session = Session.GetSession();
            try { _session.ApplicationSwitchImmediate("UG_APP_DRAFTING"); }
            catch (Exception ea) { Log("app switch warn: " + ea.Message); }
            DrawingSheet sheet;
            DraftingView view = ResolveViewStrict(parts[1].Trim(), out sheet);
            try
            {
                DrawingSheet cur = _part.DrawingSheets.CurrentDrawingSheet;
                string curName = cur != null ? cur.Name : "";
                string viewSheetName = sheet != null ? sheet.Name : "";
                if (curName.Length > 0 && curName != viewSheetName)
                    return ErrJson("view " + parts[1] + " lives on sheet '"
                        + viewSheetName + "' but the current sheet is '"
                        + curName + "' - open that sheet first");
            }
            catch (Exception ec) { Log("sheet guard warn: " + ec.Message); }

            double major = -1.0, minor = -1.0, tlen = -1.0, chamfer = 0.0;
            double drill = -1.0, lx = double.NaN, ly = double.NaN;
            double taper = 0.0;
            bool taperGiven = false;
            bool llead = false;
            double[] from = null;
            bool internal_ = false;
            bool blind = false;
            string gap = "ne";
            string label = null, lfont = "";
            for (int i = 2; i < parts.Length; i++)
            {
                string t = parts[i];
                if (t.StartsWith("major=", StringComparison.OrdinalIgnoreCase))
                    major = D(t.Substring(6));
                else if (t.StartsWith("minor=", StringComparison.OrdinalIgnoreCase))
                    minor = D(t.Substring(6));
                else if (t.StartsWith("len=", StringComparison.OrdinalIgnoreCase))
                    tlen = D(t.Substring(4));
                else if (t.StartsWith("chamfer=", StringComparison.OrdinalIgnoreCase))
                    chamfer = D(t.Substring(8));
                else if (t.StartsWith("taper=", StringComparison.OrdinalIgnoreCase))
                {
                    // 锥度 = (D大 - D小)/L：裸数 = 直径收缩率；a:b 形式 = a/b
                    // （R/Rc 管螺纹锥度 1:16，GB/T 7306）
                    taperGiven = true;
                    string tv = t.Substring(6).Trim();
                    int ci = tv.IndexOf(':');
                    if (ci > 0)
                    {
                        double ta = D(tv.Substring(0, ci));
                        double tb = D(tv.Substring(ci + 1));
                        if (ta <= 0.0 || tb <= 0.0)
                            return ErrJson("taper= ratio form expects a:b with"
                                + " a,b > 0 (got " + tv + ")");
                        taper = ta / tb;
                    }
                    else
                        taper = D(tv);
                }
                else if (t.StartsWith("blind=", StringComparison.OrdinalIgnoreCase))
                    blind = (t.Substring(6) != "0");
                else if (t.StartsWith("drill=", StringComparison.OrdinalIgnoreCase))
                    drill = D(t.Substring(6));
                else if (t.StartsWith("label=", StringComparison.OrdinalIgnoreCase))
                    label = t.Substring(6).Trim();
                else if (t.StartsWith("lfont=", StringComparison.OrdinalIgnoreCase))
                    lfont = t.Substring(6).Trim();
                else if (t.StartsWith("llead=", StringComparison.OrdinalIgnoreCase))
                    llead = (t.Substring(6) != "0");
                else if (t.StartsWith("lx=", StringComparison.OrdinalIgnoreCase))
                    lx = D(t.Substring(3));
                else if (t.StartsWith("ly=", StringComparison.OrdinalIgnoreCase))
                    ly = D(t.Substring(3));
                else if (t.StartsWith("from=", StringComparison.OrdinalIgnoreCase))
                {
                    string[] tk = t.Substring(5).Split(',');
                    if (tk.Length != 3)
                        return ErrJson("from= expects x,y,z (thread start end,"
                            + " on the cylinder axis, model coordinates)");
                    from = new double[] { D(tk[0]), D(tk[1]), D(tk[2]) };
                }
                else if (t == "internal") internal_ = true;
                else if (t.StartsWith("internal=", StringComparison.OrdinalIgnoreCase))
                    internal_ = (t.Substring(9) != "0");
                else if (t.StartsWith("gap=", StringComparison.OrdinalIgnoreCase))
                    gap = t.Substring(4).Trim().ToLowerInvariant();
                else
                    return ErrJson("unknown option: " + t);
            }
            if (major <= 0.0) return ErrJson("major= thread major diameter required (> 0)");
            if (minor <= 0.0) return ErrJson("minor= thread minor diameter required (> 0)");
            if (minor >= major)
                return ErrJson("minor must be < major (got " + V3(minor)
                    + " >= " + V3(major) + ")");
            if (tlen <= 0.0) return ErrJson("len= thread length required (> 0)");
            if (chamfer < 0.0 || chamfer >= tlen)
                return ErrJson("chamfer= must be 0..len (got " + V3(chamfer) + ")");
            if (from == null)
                return ErrJson("from=x,y,z required (thread start end, on the"
                    + " cylinder axis, model coordinates)");
            if (gap != "ne" && gap != "nw" && gap != "sw" && gap != "se")
                return ErrJson("gap= must be ne|nw|sw|se (got " + gap + ")");
            bool tapered = taperGiven && taper > 0.0;
            if (taperGiven && taper <= 0.0)
                return ErrJson("taper= must be > 0 (diameter shrink per unit"
                    + " length, e.g. taper=0.0625 or taper=1:16 for R/Rc pipe"
                    + " threads) - omit taper= for a parallel thread");
            if (tapered)
            {
                // 锥管螺纹 R/Rc（GB/T 4459.1 锥画法）：major=/minor= 是 from=
                // 端（大端）直径，直径沿螺纹向内按 taper 线性收缩
                double odV = internal_ ? major : minor;   // thin-line dia (od)
                if (taper * tlen >= odV)
                    return ErrJson("taper= consumes the thread diameter within"
                        + " len= (od at the thread end = " + V3(odV) + " - "
                        + V3(taper) + "*" + V3(tlen) + " = "
                        + V3(odV - taper * tlen) + " <= 0) - lower taper= or"
                        + " shorten len=");
            }
            if (tapered && blind)
                return ErrJson("blind= with taper= (blind tapered pipe thread,"
                    + " e.g. Rc blind) is not supported yet - the drill"
                    + " extension for a tapered tap hole has no settled"
                    + " convention here; draw the tapered thread without"
                    + " blind= and add the drill bottom with nx_draw_line");
            if (blind && !internal_)
                return ErrJson("blind= is for internal threads only (the drill"
                    + " bottom sits behind the thread) - drop blind= for external"
                    + " threads");
            if (!blind && drill > 0.0)
                return ErrJson("drill= requires blind=1 (it is the total drill"
                    + " depth of the blind hole)");
            if (blind && drill > 0.0 && drill <= tlen)
                return ErrJson("drill= must be > len (got " + V3(drill) + " <= "
                    + V3(tlen) + ") - the tapped depth cannot reach the hole"
                    + " bottom");
            if (label != null && (double.IsNaN(lx) || double.IsNaN(ly)))
                return ErrJson("label= requires lx= and ly= (sheet coordinates"
                    + " where the label note lands)");
            if (llead && label == null)
                return ErrJson("llead= requires label= (it pins the label"
                    + " note's leader to the thread-end line drawn by this"
                    + " rep)");
            if (label == null && (!double.IsNaN(lx) || !double.IsNaN(ly)))
                return ErrJson("lx=/ly= require label= (they place the label"
                    + " note)");
            if (blind && drill <= 0.0)
                drill = tlen + major / 2.0;   // 攻丝深度+0.5D 钻孔深度惯例

            List<MemberCurve> curves = CollectMemberCurves(view);
            if (curves.Count == 0)
                return ErrJson("no member curves with jid sample points in "
                    + parts[1] + " - the view has no content (empty view?)");

            // match diameter: the cylinder silhouette dia visible in the view
            // (external: the major; internal: the drilled minor); the thread
            // lines go at the OTHER diameter
            double md = internal_ ? minor : major;
            double od = internal_ ? major : minor;
            double tolDia = Math.Max(0.01 * md, 0.05);

            ViewMap vm = ViewMapResolve(view, curves);
            if (vm == null)
                return ErrJson("model->sheet mapping could not be verified"
                    + " against the view's member curves (no candidate"
                    + " passed bbox containment)");

            NXOpen.UF.UFSession uf = NXOpen.UF.UFSession.GetUFSession();

            // view direction (matrix row 2) for the face-on / edge-on test
            double[] vdir = new double[] { vm.V0, vm.V1, vm.V2 };

            // ---- classify member curves (model space) ----
            List<double[]> lines = new List<double[]>();      // p1 xyz, p2 xyz
            List<Tag> lineTags = new List<Tag>();
            List<double[]> circles = new List<double[]>();    // cx,cy,cz,r,nx,ny,nz
            List<Tag> circleTags = new List<Tag>();
            List<double[]> silAnchors = new List<double[]>(); // silhouette jid points
            foreach (MemberCurve mc in curves)
            {
                // (Silhouette) ... {(x,y,z) ...} curves embed ONE model point
                // on the cylinder surface (the silhouette generator anchor,
                // live-probed 2026-11-13) - keep it for the single-circle
                // side-representation route
                if (mc.Pts.Count == 1
                    && mc.Jid.IndexOf("Silhouette", StringComparison.OrdinalIgnoreCase) >= 0)
                {
                    silAnchors.Add(mc.Pts[0]);
                    continue;
                }
                if (mc.Pts.Count < 3) continue;
                double[] p0 = mc.Pts[0];
                double[] pF = p0;
                double best = 0.0;
                foreach (double[] p in mc.Pts)
                {
                    double dd = Len3(Sub3(p, p0));
                    if (dd > best) { best = dd; pF = p; }
                }
                if (best < 1e-9) continue;
                bool collinear = true;
                foreach (double[] p in mc.Pts)
                {
                    double[] a = Sub3(p, p0), b = Sub3(pF, p0);
                    if (Len3(Cross3(a, b)) > 1e-4 * Len3(a) * Len3(b))
                    {
                        collinear = false;
                        break;
                    }
                }
                if (collinear)
                {
                    lines.Add(new double[] { p0[0], p0[1], p0[2],
                                             pF[0], pF[1], pF[2] });
                    lineTags.Add(mc.Tag);
                }
                else
                {
                    double[] cir = FitCircle3(p0, pF,
                        mc.Pts[1] == pF ? mc.Pts[2] : mc.Pts[1]);
                    if (cir != null)
                    {
                        circles.Add(cir);
                        circleTags.Add(mc.Tag);
                    }
                }
            }

            // ---- side representation: cylinder axis from member circles ----
            // 2026-11-13 live findings: (a) cylinder SILHOUETTE lines are
            // member curves but embed only ONE model point (the generator
            // anchor, at radius R from the axis, at the face's mid span);
            // (b) the shoulder inner circle of a stacked shaft extracts as a
            // point-less "(Extracted Curve)" conic. So the side rep gets its
            // axis two ways, both requiring the matched circles to be EDGE-ON
            // (circle normal ~ perpendicular to the view direction - a face-on
            // circle in an end view must not trigger the side rep):
            //   pair route: two end-circle edges with jid points -> axis =
            //               centre line, full span verification;
            //   single route: one end circle (axis = its fitted normal) +
            //               a silhouette anchor at distance md/2 from the
            //               axis line -> same cylinder confirmed.
            string err = null;
            var created = new List<Tag>();
            string kind = null;
            string matchRoute = "";
            var sb = new StringBuilder();
            sb.Append("{\"ok\":true,\"scale\":").Append(V3(vm.S))
              .Append(",\"mapping\":\"").Append(Esc(vm.Name)).Append('"')
              .Append(",\"internal\":").Append(internal_ ? "true" : "false")
              .Append(",\"match_dia\":").Append(V3(md))
              .Append(",\"tags\":[");
            double tStart = 0.0, tEnd = 0.0, tMin = 0.0, tMax = 0.0;
            double[] axisU = null;
            List<string> candDesc = new List<string>();
            List<int> matches = new List<int>();
            for (int ic = 0; ic < circles.Count; ic++)
            {
                if (Math.Abs(circles[ic][3] - md / 2.0) >= tolDia / 2.0) continue;
                double[] nn = new double[] { circles[ic][4], circles[ic][5],
                    circles[ic][6] };
                if (Math.Abs(Dot3(nn, vdir)) > 0.3) continue;   // face-on: end view
                matches.Add(ic);
            }

            if (matches.Count >= 2)
            {
                for (int a = 0; a < matches.Count; a++)
                {
                    for (int b = a + 1; b < matches.Count; b++)
                    {
                        double[] c1 = circles[matches[a]];
                        double[] c2 = circles[matches[b]];
                        double[] c1p = new double[] { c1[0], c1[1], c1[2] };
                        double[] c2p = new double[] { c2[0], c2[1], c2[2] };
                        double[] v = Sub3(c2p, c1p);
                        double span = Len3(v);
                        if (span < 1e-6) continue;   // concentric duplicates
                        double[] u = Scale3(v, 1.0 / span);
                        double tolAxis = Math.Max(0.1, 0.01 * span);
                        double perp = Len3(Cross3(Sub3(from, c1p), u));
                        if (perp > tolAxis) continue;   // not on the axis
                        double tolOver = Math.Max(0.5, 0.1 * span);
                        double t0 = Dot3(Sub3(from, c1p), u);
                        bool atLow = t0 > -tolOver && t0 < span / 2.0;
                        bool atHigh = t0 < span + tolOver && t0 >= span / 2.0;
                        if (!atLow && !atHigh) continue;
                        int sign = atLow ? 1 : -1;
                        double tE = t0 + sign * tlen;
                        if (tE < -1e-9 || tE > span + 1e-9) continue;
                        candDesc.Add("circ(" + matches[a] + "," + matches[b]
                            + ") span=" + V3(span) + " t0=" + V3(t0));
                        if (candDesc.Count > 1) continue;
                        tStart = t0; tEnd = tE; tMin = 0.0; tMax = span;
                        axisU = u;
                        matchRoute = "cyl-pair";
                    }
                }
            }
            if (candDesc.Count == 0 && matches.Count >= 1
                && silAnchors.Count >= 1)
            {
                // single route: one matching end circle + silhouette anchors.
                // 2026-11-13 第二十四班 taper-aware branch: on a TRUE conical
                // blank (R/Rc modeled as a cone frustum) the silhouette
                // anchors sit at r(t) = md/2 - taper*t/2, so the cylinder
                // equality check fails and the old route rejected the model.
                // The cone branch inverts the anchor station from the radius,
                //   tS = (md - 2*perp) / taper,
                // and cross-checks it against the projected station |proj|:
                // the radius profile and the axis projection are independent
                // measurements, so an anchor not lying on THIS cone (radius
                // AND station) cannot satisfy both. The inverted tS then
                // plays the exact role of the cylinder tS (direction from
                // the sign of proj, extent 2*|tS| by the mid-span anchor
                // convention).
                for (int a = 0; a < matches.Count; a++)
                {
                    double[] cc = circles[matches[a]];
                    double[] cp = new double[] { cc[0], cc[1], cc[2] };
                    double[] u = new double[] { cc[4], cc[5], cc[6] };
                    double tS = double.NaN;
                    int anchorsHit = 0;
                    bool coneAnchor = false;
                    foreach (double[] sa in silAnchors)
                    {
                        double[] rel = Sub3(sa, cp);
                        double perp = Len3(Cross3(rel, u));
                        double proj = Dot3(rel, u);
                        if (Math.Abs(perp - md / 2.0) <= tolDia)
                        {
                            // cylindrical blank: the anchor radius carries no
                            // station information - fall back to the projection
                            anchorsHit++;
                            tS = proj;
                            continue;
                        }
                        if (tapered && perp < md / 2.0)
                        {
                            double tInv = (md - 2.0 * perp) / taper;
                            double tolAnchor = Math.Max(0.5, 0.1 * Math.Abs(proj));
                            if (Math.Abs(tInv - Math.Abs(proj)) > tolAnchor)
                                continue;   // anchor not on this cone surface
                            anchorsHit++;
                            tS = proj >= 0.0 ? tInv : -tInv;
                            coneAnchor = true;
                            continue;
                        }
                        continue;   // off-blank anchor (neighbouring feature)
                    }
                    if (anchorsHit == 0 || double.IsNaN(tS)) continue;
                    if (Math.Abs(tS) < 1e-6) continue;   // anchor at circle plane
                    double tolOver = Math.Max(0.5, 0.2 * Math.Abs(tS));
                    double t0 = Dot3(Sub3(from, cp), u);
                    double perpF = Len3(Cross3(Sub3(from, cp), u));
                    if (perpF > 0.1) continue;           // from not on the axis
                    if (Math.Abs(t0) > tolOver) continue;
                    int sign = tS > 0 ? 1 : -1;          // thread toward the body
                    double tE = t0 + sign * tlen;
                    if (sign * tE < -1e-9) continue;     // thread away from body
                    candDesc.Add((coneAnchor ? "cone-sil" : "cyl-sil")
                        + " circ(" + matches[a] + ") tS=" + V3(tS)
                        + " t0=" + V3(t0));
                    if (candDesc.Count > 1) continue;
                    tStart = t0; tEnd = tE;
                    tMin = Math.Min(0.0, 2.0 * tS);
                    tMax = Math.Max(0.0, 2.0 * tS);
                    axisU = u;
                    matchRoute = coneAnchor ? "cone-sil" : "cyl-sil";
                }
            }

            if (candDesc.Count == 0 && tapered)
            {
                // cone pair route (2026-11-13 第二十四班, live-probed): a TRUE
                // conical blank (revolved R/Rc frustum) shows its two end
                // circles with DIFFERENT radii and NO silhouette anchors, so
                // both cylinder routes fail. Two edge-on circles whose radius
                // difference over the centre span reproduces the requested
                // taper identify the thread cone; from= must land on the axis
                // AT one of the two circle stations (the thread starts at a
                // real face) where the cone radius equals the match diameter,
                // and the thread runs toward the SMALLER radius (taper
                // shrinks along the thread) staying inside the blank span.
                List<int> edgeOn = new List<int>();
                for (int ic = 0; ic < circles.Count; ic++)
                {
                    double[] nn = new double[] { circles[ic][4], circles[ic][5],
                        circles[ic][6] };
                    if (Math.Abs(Dot3(nn, vdir)) > 0.3) continue;
                    edgeOn.Add(ic);
                }
                double tolTaper = Math.Max(0.001, 0.05 * taper);
                for (int a = 0; a < edgeOn.Count; a++)
                {
                    for (int b = a + 1; b < edgeOn.Count; b++)
                    {
                        double[] c1 = circles[edgeOn[a]];
                        double[] c2 = circles[edgeOn[b]];
                        double[] c1p = new double[] { c1[0], c1[1], c1[2] };
                        double[] c2p = new double[] { c2[0], c2[1], c2[2] };
                        double[] v = Sub3(c2p, c1p);
                        double span = Len3(v);
                        if (span < 1e-6) continue;   // concentric duplicates
                        double[] uu = Scale3(v, 1.0 / span);
                        double[] n1 = new double[] { c1[4], c1[5], c1[6] };
                        double[] n2 = new double[] { c2[4], c2[5], c2[6] };
                        if (Len3(Cross3(n1, uu)) > 0.05
                            || Len3(Cross3(n2, uu)) > 0.05)
                            continue;   // circle planes not parallel to the axis
                        double taperPair = 2.0 * Math.Abs(c1[3] - c2[3]) / span;
                        if (Math.Abs(taperPair - taper) > tolTaper) continue;
                        double tolAxis = Math.Max(0.1, 0.01 * span);
                        double perpF = Len3(Cross3(Sub3(from, c1p), uu));
                        if (perpF > tolAxis) continue;   // from not on the axis
                        double t0 = Dot3(Sub3(from, c1p), uu);
                        double tolOver = Math.Max(0.5, 0.1 * span);
                        bool atC1 = t0 > -tolOver && t0 < tolOver;
                        bool atC2 = t0 < span + tolOver && t0 > span - tolOver;
                        if (!atC1 && !atC2) continue;   // from= mid-blank: no face
                        double rT0 = c1[3] + (c2[3] - c1[3]) * (t0 / span);
                        if (Math.Abs(rT0 - md / 2.0) > tolDia) continue;
                        int sgn = c2[3] < c1[3] ? 1 : -1;   // toward smaller radius
                        double tE = t0 + sgn * tlen;
                        if (tE < -1e-9 || tE > span + 1e-9) continue;
                        candDesc.Add("cone-pair circ(" + edgeOn[a] + ","
                            + edgeOn[b] + ") span=" + V3(span) + " t0=" + V3(t0));
                        if (candDesc.Count > 1) continue;
                        tStart = t0; tEnd = tE; tMin = 0.0; tMax = span;
                        axisU = uu;
                        matchRoute = "cone-pair";
                    }
                }
            }

            if (candDesc.Count > 1)
            {
                return ErrJson("thread cylinder ambiguous - " + candDesc.Count
                    + " cylinder candidates match dia " + V3(md) + ": "
                    + string.Join("; ", candDesc.ToArray())
                    + " - draw each thread with its own from= end point");
            }
            if (candDesc.Count == 1 && axisU != null)
            {
                kind = "side";
                // sheet geometry: everything is the image of a model point
                // (tEnd - tStart already carries the sign)
                double[] pEnd = new double[] {
                    from[0] + axisU[0] * (tEnd - tStart),
                    from[1] + axisU[1] * (tEnd - tStart),
                    from[2] + axisU[2] * (tEnd - tStart) };
                double sx1, sy1, sx2, sy2;
                vm.Map(from, out sx1, out sy1);
                vm.Map(pEnd, out sx2, out sy2);
                double ax = sx2 - sx1, ay = sy2 - sy1;
                double alen = Math.Sqrt(ax * ax + ay * ay);
                if (alen < 1e-9)
                    err = "thread region collapses in the sheet mapping (len too small at scale "
                        + V3(vm.S) + ")";
                if (err == null)
                {
                    double px = -ay / alen, py = ax / alen;   // sheet perpendicular
                    // 锥管螺纹（taper=，2026-11-13 第二十三班）：直径沿螺纹向
                    // 内按 taper 收缩，牙底细实线对与终止线都按各自站点直径
                    // 画（GB/T 4459.1 锥画法：牙底线平行于锥体母线/牙顶轮廓）
                    double shrink = tapered ? taper * tlen : 0.0;
                    double wThread = od / 2.0 * vm.S;         // thin lines offset at from=
                    double wThread2 = (od - shrink) / 2.0 * vm.S;   // ...at the thread end
                    // thread-end line spans between the 牙顶 silhouette lines
                    // (external: major, internal: the drilled minor)
                    double wSpan = md / 2.0 * vm.S;           // ...at from=
                    double wSpan2 = (md - shrink) / 2.0 * vm.S;     // ...at the thread end
                    double cStart = chamfer * vm.S;           // sheet chamfer inset
                    // chamfer only shrinks the thin lines' start
                    double t1x = sx1 + ax / alen * cStart;
                    double t1y = sy1 + ay / alen * cStart;
                    AddSheetLine(uf, created, t1x + px * wThread, t1y + py * wThread,
                        sx2 + px * wThread2, sy2 + py * wThread2, 1, ref err);
                    AddSheetLine(uf, created, t1x - px * wThread, t1y - py * wThread,
                        sx2 - px * wThread2, sy2 - py * wThread2, 1, ref err);
                    AddSheetLine(uf, created, sx2 - px * wSpan2, sy2 - py * wSpan2,
                        sx2 + px * wSpan2, sy2 + py * wSpan2, 3, ref err);
                    if (err == null && blind)
                    {
                        // 盲孔内螺纹：终止线下方画未攻丝孔壁延长（小径对）
                        // + 120° 钻尖锥（顶角，刀尖在轴线上）——粗实线
                        // （真实表面）。锥尖超过 drill= 深度
                        // wall/tan(60°)（GB/T 4459.1 盲孔画法）。
                        double wall = md / 2.0 * vm.S;
                        double extSheet = (drill - tlen) * vm.S;
                        double tipSheet = wall / Math.Tan(Math.PI / 3.0);
                        double ux = ax / alen, uy = ay / alen;
                        double ex = sx2 + ux * extSheet, ey = sy2 + uy * extSheet;
                        double tx = ex + ux * tipSheet, ty = ey + uy * tipSheet;
                        AddSheetLine(uf, created, sx2 + px * wall, sy2 + py * wall,
                            ex + px * wall, ey + py * wall, 3, ref err);
                        AddSheetLine(uf, created, sx2 - px * wall, sy2 - py * wall,
                            ex - px * wall, ey - py * wall, 3, ref err);
                        AddSheetLine(uf, created, ex + px * wall, ey + py * wall,
                            tx, ty, 3, ref err);
                        AddSheetLine(uf, created, ex - px * wall, ey - py * wall,
                            tx, ty, 3, ref err);
                    }
                    if (err == null)
                    {
                        foreach (Tag tt in created) sb.Append(tt).Append(',');
                        sb.Length--;   // drop trailing comma
                        sb.Append("],\"kind\":\"side\",\"match_route\":\"")
                          .Append(matchRoute == null ? "" : matchRoute)
                          .Append("\",\"start\":[")
                          .Append(V3(sx1)).Append(',').Append(V3(sy1)).Append("],\"end\":[")
                          .Append(V3(sx2)).Append(',').Append(V3(sy2)).Append("],\"thread_offset\":")
                          .Append(V3(wThread)).Append(",\"end_line_half_span\":").Append(V3(wSpan))
                          .Append(",\"model_t\":[").Append(V3(tStart)).Append(',')
                          .Append(V3(tEnd)).Append("],\"model_extent\":[")
                          .Append(V3(tMin)).Append(',').Append(V3(tMax)).Append("],")
                          .Append("\"blind\":").Append(blind ? "true" : "false")
                          .Append(blind ? ",\"drill\":" + V3(drill) : "")
                          .Append(tapered ? ",\"taper\":" + V3(taper)
                              + ",\"od_end\":" + V3(od - taper * tlen)
                              + ",\"md_end\":" + V3(md - taper * tlen) : "")
                          .Append(',');
                    }
                }
            }

            // ---- end representation: FACE-ON matching circle ----
            if (kind == null && err == null)
            {
                if (blind)
                    err = "blind= applies to the side representation only - the"
                        + " end view (3/4 arc) shows no drill bottom; draw the"
                        + " blind thread on the section/side view";
                // face-on circles only (normal ~ view direction); several
                // coaxial edges of the same cylinder (e.g. the shoulder
                // circle and the far end circle of a stacked shaft) project
                // to the SAME drawn circle - dedupe by mapped centre
                List<int> hits = new List<int>();
                List<double[]> hitCenters = new List<double[]>();
                for (int ic = 0; ic < circles.Count; ic++)
                {
                    if (Math.Abs(circles[ic][3] - md / 2.0) >= tolDia / 2.0)
                        continue;
                    double[] nn = new double[] { circles[ic][4], circles[ic][5],
                        circles[ic][6] };
                    if (Math.Abs(Dot3(nn, vdir)) < 0.9) continue;   // not face-on
                    double mx, my;
                    vm.Map(new double[] { circles[ic][0], circles[ic][1],
                        circles[ic][2] }, out mx, out my);
                    bool dup = false;
                    foreach (double[] hc in hitCenters)
                        if (Math.Abs(hc[0] - mx) < 0.1 && Math.Abs(hc[1] - my) < 0.1)
                        {
                            dup = true;
                            break;
                        }
                    if (!dup)
                    {
                        hits.Add(ic);
                        hitCenters.Add(new double[] { mx, my });
                    }
                }
                if (hits.Count == 0)
                    err = "no cylinder found for the thread: no circle member"
                        + " curve of radius " + V3(md / 2.0) + " ("
                        + circles.Count + " circles, " + lines.Count
                        + " straight member curves, " + silAnchors.Count
                        + " silhouette anchors scanned) matched edge-on (side)"
                        + " or face-on (end) - check major=/minor=/internal"
                        + " and that the view shows the thread cylinder";
                else if (hits.Count > 1)
                {
                    var ds = new List<string>();
                    for (int k = 0; k < hits.Count; k++)
                        ds.Add("circle c=(" + V3(circles[hits[k]][0]) + ","
                            + V3(circles[hits[k]][1]) + ","
                            + V3(circles[hits[k]][2]) + ") r="
                            + V3(circles[hits[k]][3]) + " sheet=("
                            + V3(hitCenters[k][0]) + "," + V3(hitCenters[k][1]) + ")");
                    err = "thread cylinder ambiguous - " + hits.Count
                        + " distinct circle positions match dia " + V3(md)
                        + ": " + string.Join("; ", ds.ToArray());
                }
                else
                {
                    int h = hits[0];
                    double[] c = circles[h];
                    double cxm = hitCenters[0][0], cym = hitCenters[0][1];
                    double w = od / 2.0 * vm.S;
                    kind = "end";   // the response JSON used a literal here
                                    // before; the llead block needs the value
                    if (err == null)
                    {
                        double q0 = (gap == "ne") ? 0.0 : (gap == "nw") ? 90.0
                            : (gap == "sw") ? 180.0 : 270.0;
                        Tag t = CreateSheetArc(uf, cxm, cym, w,
                            q0 + 90.0, q0 + 360.0, ref err);
                        if (err == null)
                        {
                            created.Add(t);
                            uf.Obj.SetLineWidth(t, 1);
                            uf.Obj.SetFont(t, 1);
                            foreach (Tag tt in created) sb.Append(tt).Append(',');
                            sb.Length--;
                            sb.Append("],\"kind\":\"end\",\"center\":[")
                              .Append(V3(cxm)).Append(',').Append(V3(cym)).Append("],\"radius\":")
                              .Append(V3(w)).Append(",\"gap\":\"").Append(gap)
                              .Append("\",\"arc_deg\":[").Append(V3(q0 + 90.0)).Append(',')
                              .Append(V3(q0 + 360.0)).Append("],")
                              .Append(tapered ? "\"taper\":" + V3(taper) + "," : "");
                        }
                    }
                }
            }

            // label note (螺纹规格标注): plain note (no leader - leaders to
            // sheet curves are untested; use nx_create_note lv/lb/le against
            // a real hole edge when a leader is needed). Same DraftingNoteBuilder
            // recipe as nx_create_note (TopLeft anchor at the given point);
            // failure rolls the thread lines back with it.
            if (err == null && label != null)
            {
                try
                {
                    NXOpen.Annotations.DraftingNoteBuilder nb =
                        _part.Annotations.CreateDraftingNoteBuilder(null);
                    try
                    {
                        if (lfont.Length > 0)
                        {
                            string avail;
                            int fid = FindCharacterFontByName(lfont, out avail);
                            if (fid <= 0)
                            {
                                try { fid = _part.Fonts.AddFont(lfont); }
                                catch (Exception af)
                                { avail = avail + "; AddFont failed: " + af.Message; }
                            }
                            if (fid <= 0)
                                err = "thread label font '" + lfont
                                    + "' not resolvable (table: " + avail + ")";
                            else
                                nb.Style.LetteringStyle.GeneralTextFont = fid;
                        }
                        double[] lmid = null;
                        if (err == null && llead)
                        {
                            // 规格标注指引线（2026-11-13 第二十四班，探针
                            // nx_probe_leader 钉死语义）：side 表示钉到
                            // 终止线（第三条线 created[2]）——null 视图 +
                            // 图纸坐标中点，箭头才落在曲线上。
                            // 2026-11-14 第二十五班：端视图也可挂——钉到
                            // 本 rep 画的 3/4 细实线弧（created[0]），锚点
                            // =弧中跨度角（SheetCurveAnchor AskArcData）。
                            if (kind == "side" && created.Count >= 3)
                            {
                                LeaderOpts lo = new LeaderOpts();
                                lo.Lt = ((int)created[2]).ToString();
                                err = AttachLeader(lo, nb.Leader);
                                if (err != null)
                                    err = "thread label leader failed: " + err;
                                lmid = lo.LeaderMid;
                            }
                            else if (kind == "end" && created.Count >= 1)
                            {
                                LeaderOpts lo = new LeaderOpts();
                                lo.Lt = ((int)created[0]).ToString();
                                err = AttachLeader(lo, nb.Leader);
                                if (err != null)
                                    err = "thread label leader failed: " + err;
                                lmid = lo.LeaderMid;
                            }
                            else
                                err = "llead= needs a side representation"
                                    + " (leader pins to the thread-end line)"
                                    + " or an end representation (leader pins"
                                    + " to the 3/4 arc); this rep drew neither";
                        }
                        if (err == null)
                        {
                            string[] llines = label.Split('|');
                            for (int i = 0; i < llines.Length; i++)
                                llines[i] = llines[i].Trim();
                            nb.Text.TextBlock.SetText(llines);
                            nb.Origin.OriginPoint = new Point3d(lx, ly, 0.0);
                            nb.Origin.Anchor =
                                NXOpen.Annotations.OriginBuilder.AlignmentPosition.TopLeft;
                            NXObject annObj = nb.Commit();
                            try { annObj.SetName("MCP_THREAD_LABEL"); } catch { }
                            string njid = "";
                            try { njid = annObj.JournalIdentifier ?? ""; } catch { }
                            sb.Append("\"note_tag\":").Append(annObj.Tag)
                              .Append(",\"note_jid\":\"").Append(Esc(njid))
                              .Append("\",\"label\":\"").Append(Esc(label))
                              .Append("\",\"label_pos\":[").Append(V3(lx))
                              .Append(',').Append(V3(ly)).Append("],")
                              .Append(lmid != null
                                  ? "\"leader_mid\":[" + V3(lmid[0]) + ','
                                    + V3(lmid[1]) + "],"
                                  : "");
                        }
                    }
                    finally { try { nb.Destroy(); } catch { } }
                    if (err == null)
                    {
                        try { _part.DrawingSheets.RefreshCurrentSheet(); }
                        catch (Exception er) { Log("sheet refresh warn: " + er.Message); }
                    }
                }
                catch (Exception en)
                {
                    err = "thread label note failed: " + en.Message;
                }
            }

            if (err != null)
            {
                // roll back anything already drawn before the failure
                foreach (Tag tt in created)
                {
                    try { uf.Obj.DeleteObject(tt); } catch { }
                }
                return ErrJson("nx_draw_thread failed: " + err);
            }
            sb.Append("\"result\":\"").Append(Esc("thread representation ("
                + (kind == "side" ? "side view: 2 thin thread lines + thread-end line"
                                   : "end view: 3/4 arc") + ") drawn on " + view.Name))
              .Append("\"}");
            return sb.ToString();
        }
        catch (Exception e)
        {
            return ErrJson("draw_thread failed: " + e.Message);
        }
    }

    private static void AddSheetLine(NXOpen.UF.UFSession uf, List<Tag> created,
        double x1, double y1, double x2, double y2, int width, ref string err)
    {
        if (err != null) return;
        Tag t = CreateSheetLine(uf, x1, y1, x2, y2, width, ref err);
        if (err == null) created.Add(t);
    }

    private static double[] Head3(double[] line6)
    {
        return new double[] { line6[0], line6[1], line6[2] };
    }
    private static double[] Tail3(double[] line6)
    {
        return new double[] { line6[3], line6[4], line6[5] };
    }

    // Sheet-space line creation with GB/T width (width 1 = thin 牙底细实线,
    // 3 = thick 终止线粗实线) via the typed .NET enum (UF_OBJ_set_width's
    // integer codes proved unreliable live - "第二个参数无效").
    // Read-back: the stored endpoints must match what was asked.
    private static Tag CreateSheetLine(NXOpen.UF.UFSession uf,
        double x1, double y1, double x2, double y2, int width, ref string err)
    {
        NXOpen.UF.UFCurve.Line ld = new NXOpen.UF.UFCurve.Line();
        ld.start_point = new double[] { x1, y1, 0.0 };
        ld.end_point = new double[] { x2, y2, 0.0 };
        Tag lineTag;
        uf.Curve.CreateLine(ref ld, out lineTag);
        if (lineTag == Tag.Null)
        {
            err = "UF_CURVE_create_line returned a null tag";
            return Tag.Null;
        }
        try
        {
            var lo = NXOpen.Utilities.NXObjectManager.Get(lineTag)
                as NXOpen.Line;
            if (lo != null)
            {
                lo.LineWidth = (width == 3)
                    ? NXOpen.DisplayableObject.ObjectWidth.Thick
                    : NXOpen.DisplayableObject.ObjectWidth.Thin;
                lo.LineFont = NXOpen.DisplayableObject.ObjectFont.Solid;
            }
        }
        catch (Exception ew) { Log("thread line width warn: " + ew.Message); }
        NXOpen.UF.UFCurve.Line rb = new NXOpen.UF.UFCurve.Line();
        uf.Curve.AskLineData(lineTag, out rb);
        double e = Math.Max(
            Math.Abs(rb.start_point[0] - x1) + Math.Abs(rb.start_point[1] - y1),
            Math.Abs(rb.end_point[0] - x2) + Math.Abs(rb.end_point[1] - y2));
        if (e > 1e-6)
        {
            err = "line did not land where asked (err "
                + e.ToString("G3", CultureInfo.InvariantCulture) + ")";
            return Tag.Null;
        }
        return lineTag;
    }

    // Sheet-space arc creation (degrees, CCW), thin solid font.
    private static Tag CreateSheetArc(NXOpen.UF.UFSession uf,
        double cx, double cy, double r, double a0deg, double a1deg, ref string err)
    {
        Tag matrixTag;
        SheetIdentityMatrixTag(uf, out matrixTag);
        NXOpen.UF.UFCurve.Arc ad = new NXOpen.UF.UFCurve.Arc();
        ad.matrix_tag = matrixTag;
        ad.start_angle = a0deg * Math.PI / 180.0;
        ad.end_angle = a1deg * Math.PI / 180.0;
        ad.arc_center = new double[] { cx, cy, 0.0 };
        ad.radius = r;
        Tag arcTag;
        uf.Curve.CreateArc(ref ad, out arcTag);
        if (arcTag == Tag.Null)
        {
            err = "UF_CURVE_create_arc returned a null tag";
            return Tag.Null;
        }
        try
        {
            var ao = NXOpen.Utilities.NXObjectManager.Get(arcTag)
                as NXOpen.Arc;
            if (ao != null)
            {
                ao.LineWidth = NXOpen.DisplayableObject.ObjectWidth.Thin;
                ao.LineFont = NXOpen.DisplayableObject.ObjectFont.Solid;
            }
        }
        catch (Exception ew) { Log("thread arc width warn: " + ew.Message); }
        NXOpen.UF.UFCurve.Arc rb = new NXOpen.UF.UFCurve.Arc();
        uf.Curve.AskArcData(arcTag, out rb);
        double ce = Math.Abs(rb.arc_center[0] - cx) + Math.Abs(rb.arc_center[1] - cy);
        double re = Math.Abs(rb.radius - r);
        if (ce > 1e-6 || re > 1e-6)
        {
            err = "arc did not land where asked (centre err "
                + ce.ToString("G3", CultureInfo.InvariantCulture) + ", radius err "
                + re.ToString("G3", CultureInfo.InvariantCulture) + ")";
            return Tag.Null;
        }
        return arcTag;
    }

    // nx_create_hole_table <view> <x> <y>  (2026-11-12 shift 20 - §8 收口)
    // former diagnostic name nx_probe_holetable2. Hole table with VIEW
    // MEMBER CURVES:
    // the 2026-11-05 matrix fed MODEL edges and NX rejected them
    // ("所选对象无效"); the J2-discovered DraftingBodies -> DraftingCurves
    // chain makes the in-view hole objects reachable. Circles are
    // classified by a 3-point fit of the sample coordinates embedded in
    // each DraftingCurve JournalIdentifier; the ordinate origin reuses a
    // straight member curve (view-associated, as the old matrix row 3
    // wanted). Records the exact Commit error or the created-table count.
    private static string CreateHoleTable2(string[] parts)
    {
        if (_part == null) return ErrJson("no active part");
        if (parts.Length < 4)
            return ErrJson("usage: nx_create_hole_table <view> <x> <y>"
                + " [origin=x,y[,z]]");
        try
        {
            if (_session == null) _session = Session.GetSession();
            try { _session.ApplicationSwitchImmediate("UG_APP_DRAFTING"); }
            catch (Exception ea) { Log("app switch warn: " + ea.Message); }
            DrawingSheet sheet;
            DraftingView view = ResolveViewStrict(parts[1].Trim(), out sheet);
            double posx = D(parts[2]);
            double posy = D(parts[3]);

            // optional ordinate origin override: a model-space datum point
            // (default keeps the 2026-11-12 behaviour: the first straight
            // member curve's sample point). Measured distances (X/Y columns)
            // are model-space distances from this point.
            double[] originGiven = null;
            for (int i = 4; i < parts.Length; i++)
            {
                string t = parts[i];
                if (t.StartsWith("origin=", StringComparison.OrdinalIgnoreCase))
                {
                    string[] tk = t.Substring(7).Split(',');
                    if (tk.Length < 2 || tk.Length > 3)
                        return ErrJson("origin= expects x,y[,z] (model coordinates)");
                    originGiven = new double[] { D(tk[0]), D(tk[1]),
                        tk.Length == 3 ? D(tk[2]) : 0.0 };
                }
                else
                    return ErrJson("unknown option: " + t);
            }

            List<DisplayableObject> circles = new List<DisplayableObject>();
            DisplayableObject straightRef = null;
            List<string> info = new List<string>();
            List<string> holeInfo = new List<string>();
            foreach (NXOpen.Drawings.DraftingBody db in view.DraftingBodies)
            {
                foreach (NXOpen.Drawings.DraftingCurve dc in db.DraftingCurves)
                {
                    string jid = "";
                    try { jid = dc.JournalIdentifier ?? ""; } catch { }
                    if (jid.Length == 0) continue;
                    var rx = new System.Text.RegularExpressions.Regex(
                        "\\(([-0-9.eE+]+),([-0-9.eE+]+),([-0-9.eE+]+)\\)");
                    var ms = rx.Matches(jid);
                    if (ms.Count < 3) continue;
                    double[] xs = new double[3], ys = new double[3];
                    for (int k = 0; k < 3; k++)
                    {
                        xs[k] = D(ms[k].Groups[1].Value.Replace(",", "."));
                        ys[k] = D(ms[k].Groups[2].Value.Replace(",", "."));
                    }
                    double d2 = 2.0 * (xs[0] * (ys[1] - ys[2])
                        + xs[1] * (ys[2] - ys[0]) + xs[2] * (ys[0] - ys[1]));
                    if (Math.Abs(d2) < 1e-9)
                    {
                        if (straightRef == null) straightRef = dc;
                        continue;
                    }
                    double a = xs[0] * xs[0] + ys[0] * ys[0];
                    double b = xs[1] * xs[1] + ys[1] * ys[1];
                    double c = xs[2] * xs[2] + ys[2] * ys[2];
                    double ux = (a * (ys[1] - ys[2]) + b * (ys[2] - ys[0])
                        + c * (ys[0] - ys[1])) / d2;
                    double uy = (a * (xs[2] - xs[1]) + b * (xs[0] - xs[2])
                        + c * (xs[1] - xs[0])) / d2;
                    double rad = Math.Sqrt((xs[0] - ux) * (xs[0] - ux)
                        + (ys[0] - uy) * (ys[0] - uy));
                    if (rad < 0.01) continue;
                    circles.Add(dc);
                    info.Add("circle r=" + V3(rad) + " at (" + V3(ux) + ","
                        + V3(uy) + ")");
                    holeInfo.Add("{\"r\":" + V3(rad) + ",\"cx\":" + V3(ux)
                        + ",\"cy\":" + V3(uy) + "}");
                }
            }
            if (circles.Count == 0)
                return ErrJson("no circular member curves found in " + parts[1]
                    + " - run nx_probe_viewcurves first");
            if (straightRef == null && originGiven == null)
                return ErrJson("no straight member curve for the ordinate origin"
                    + " - pass origin=x,y (model coordinates) to pin the datum"
                    + " explicitly");

            int before = 0;
            try { before = _part.Annotations.HoleTables.ToArray().Length; }
            catch { }
            NXOpen.Annotations.HoleTableBuilder hb =
                _part.Annotations.HoleTables.CreateHoleTableBuilder(null);
            string err = null;
            string jid2out = "";
            int added = 0;
            try
            {
                foreach (NXObject o in circles)
                {
                    try
                    {
                        string cj = "";
                        try { cj = ((NXOpen.Drawings.DraftingCurve)o).JournalIdentifier ?? ""; }
                        catch { }
                        var rx2 = new System.Text.RegularExpressions.Regex(
                            "\\(([-0-9.eE+]+),([-0-9.eE+]+),([-0-9.eE+]+)\\)");
                        var m2 = rx2.Matches(cj);
                        Point3d pick = new Point3d(0, 0, 0);
                        if (m2.Count >= 1)
                            pick = new Point3d(
                                D(m2[0].Groups[1].Value.Replace(",", ".")),
                                D(m2[0].Groups[2].Value.Replace(",", ".")),
                                D(m2[0].Groups[3].Value.Replace(",", ".")));
                        hb.SelectedObjects.Add(o, view, pick);
                        added++;
                    }
                    catch (Exception eo) { Log("ht2 select warn: " + eo.Message); }
                }
                try { hb.Origin.AnnotationView.SetValue(view, view,
                    new Point3d(posx, posy, 0.0)); }
                catch (Exception ev) { Log("ht2 view warn: " + ev.Message); }
                try
                {
                    // ordinate origin datum: origin= override (model-space
                    // point, 2026-11-13) or the legacy default (first straight
                    // member curve's sample point)
                    Point3d corner;
                    if (originGiven != null)
                        corner = new Point3d(originGiven[0], originGiven[1],
                            originGiven[2]);
                    else
                    {
                        string sj = "";
                        try { sj = ((NXOpen.Drawings.DraftingCurve)straightRef)
                            .JournalIdentifier ?? ""; }
                        catch { }
                        var rx3 = new System.Text.RegularExpressions.Regex(
                            "\\(([-0-9.eE+]+),([-0-9.eE+]+),([-0-9.eE+]+)\\)");
                        var m3 = rx3.Matches(sj);
                        corner = new Point3d(0, 0, 0);
                        if (m3.Count >= 1)
                            corner = new Point3d(
                                D(m3[0].Groups[1].Value.Replace(",", ".")),
                                D(m3[0].Groups[2].Value.Replace(",", ".")),
                                D(m3[0].Groups[3].Value.Replace(",", ".")));
                    }
                    // old-matrix row 5: the ordinate origin must be a POINT
                    // object (a bare curve assoc fails "坐标原点无效")
                    NXOpen.Point opt = null;
                    try { opt = _part.Points.CreatePoint(corner); }
                    catch (Exception epc) { Log("ht2 point warn: " + epc.Message); }
                    if (opt != null)
                        hb.OrdinateOrigin.SetValue(opt, view, corner);
                    else if (originGiven == null)
                        hb.OrdinateOrigin.SetValue(straightRef, view, corner);
                    else
                        err = "ordinate origin point creation failed for origin="
                            + originGiven[0] + "," + originGiven[1];
                }
                catch (Exception ev2) { Log("ht2 ordinate warn: " + ev2.Message); }
                hb.Origin.OriginPoint = new Point3d(posx, posy, 0.0);
                try
                {
                    NXObject obj = hb.Commit();
                    if (obj != null)
                    {
                        try { obj.SetName("MCP_HOLE_TABLE2"); } catch { }
                        try { jid2out = obj.JournalIdentifier; } catch { }
                    }
                }
                catch (Exception hc) { err = hc.Message; }
            }
            finally { try { hb.Destroy(); } catch { } }
            if (err != null)
                return ErrJson("hole table [member curves] failed: " + err
                    + " (added " + added + " circle(s): "
                    + string.Join("; ", info.ToArray()) + ")");
            int after = 0;
            try { after = _part.Annotations.HoleTables.ToArray().Length; }
            catch { }
            return "{\"ok\":true,\"hole_table_jid\":\"" + Esc(jid2out)
                + "\",\"hole_count\":" + added
                + ",\"origin\":[" + (originGiven != null
                    ? V3(originGiven[0]) + "," + V3(originGiven[1])
                      + "," + V3(originGiven[2])
                    : "")
                + "],\"holes\":[" + string.Join(",", holeInfo.ToArray())
                + "],\"result\":\"" + Esc("hole table created from "
                + added + " member curve(s), tables " + before + "->" + after)
                + "\"}";
        }
        catch (Exception e)
        {
            return ErrJson("probe_holetable2 failed: " + e.Message);
        }
    }

    // ResolveFeatureSpec - feature by JournalIdentifier / localized name
    // (exact first, then unique case-insensitive substring; ambiguous
    // rejected). Shared rules with nx_set_feature_suppressed. Returns
    // null when not found / ambiguous.
    private static Feature ResolveFeatureSpec(string want)
    {
        Feature[] all = _part.Features.ToArray();
        Feature target = null;
        int hits = 0;
        for (int i = 0; i < all.Length; i++)
        {
            string jid = "", nm = "";
            try { jid = all[i].JournalIdentifier; } catch { }
            try { nm = all[i].GetFeatureName(); } catch { }
            bool exact = (jid == want) || (nm == want);
            bool sub = !exact &&
                ((jid.Length > 0 && jid.IndexOf(want, StringComparison.OrdinalIgnoreCase) >= 0) ||
                 (nm.Length > 0 && nm.IndexOf(want, StringComparison.OrdinalIgnoreCase) >= 0));
            if (exact) { return all[i]; }
            if (sub) { hits++; if (target == null) target = all[i]; }
        }
        if (hits > 1) return null;   // ambiguous - caller reports
        return target;
    }

    // nx_list_feature_exps <feature_spec>  (2026-11-12 shift 19/20; internal
    // probe alias nx_probe_feat_exps) — feature expression readback for
    // UF form features (slot dia/width/length, groove diameter/width...).
    // The .NET UFModl wrapper of AskExpsOfFeature returns out Tag[]
    // (wrapper-allocated, NOT the C-header StringList) - the marshal
    // death sentence feared in §14 does not apply. Exp tags are converted
    // to NXOpen.Expression via NXObjectManager.Get (name + RightHandSide
    // + numeric value); descriptions via AskExpDescOfFeat (out arrays).
    // Live-pinned: a rect slot reports p<w>/p<d>/p<len> ("Width"/"Depth"/
    // "Length"), a groove p2="Groove Diameter" p3="Width".
    // <feature_spec>: raw session tag (nx_create_* responses) | 1-based
    // nx_list_features index | feature JournalIdentifier / localized name
    // (exact, then unique substring - same rules as
    // nx_set_feature_suppressed). Raw tags are SESSION-SCOPED (live:
    // save/reopen invalidates them, "特征标记无效") - after a reopen
    // address by jid or index.
    // IMPORTANT (§14 verdict): a UF groove has NO position expression -
    // its axial anchor is not expression-driven, so RPO-via-expressions
    // is dead for groove POSITIONING (dia/width still editable).
    // Pair with nx_set_feature_exp for live parametric edits.
    private static string ProbeFeatExps(string[] parts)
    {
        if (_part == null) return ErrJson("no active part");
        if (parts.Length < 2)
            return ErrJson("usage: nx_probe_feat_exps <feature_tag>");
        try
        {
            if (_session == null) _session = Session.GetSession();
            NXOpen.UF.UFSession uf = NXOpen.UF.UFSession.GetUFSession();
            string spec = parts[1].Trim();
            int n = 0;
            Tag[] exps;
            Tag featTag = Tag.Null;
            int asInt;
            if (int.TryParse(spec, out asInt) && asInt > 0)
            {
                featTag = (Tag)asInt;   // raw session tag first
            }
            else
            {
                Feature rf = ResolveFeatureSpec(spec);
                if (rf == null)
                    return ErrJson("feature not found: " + spec
                        + " (use a feature_tag from nx_create_* responses,"
                        + " a 1-based nx_list_features index, or the feature"
                        + " name / JournalIdentifier)");
                featTag = rf.Tag;
            }
            try
            {
                uf.Modl.AskExpsOfFeature(featTag, out n, out exps);
            }
            catch (Exception et)
            {
                // raw tag may be stale (save/reopen) - fall back to the
                // 1-based nx_list_features index reading of the same int
                if (int.TryParse(spec, out asInt) && asInt > 0
                    && asInt <= _part.Features.ToArray().Length)
                {
                    featTag = _part.Features.ToArray()[asInt - 1].Tag;
                    uf.Modl.AskExpsOfFeature(featTag, out n, out exps);
                }
                else
                    return ErrJson("invalid feature spec '" + spec
                        + "' - " + et.Message
                        + " (after a save/reopen address the feature by its"
                        + " feature_jid or a 1-based nx_list_features index)");
            }
            string[] descs = null;
            try
            {
                int nd = 0;
                string[] d2;
                Tag[] t2;
                uf.Modl.AskExpDescOfFeat(featTag, out nd, out d2, out t2);
                if (nd == n) descs = d2;
                else Log("exp desc count mismatch " + nd + " vs " + n);
            }
            catch (Exception ed) { Log("exp desc warn: " + ed.Message); }
            var sb = new StringBuilder();
            sb.Append("{\"ok\":true,\"feature_tag\":").Append(featTag)
              .Append(",\"count\":").Append(n).Append(",\"exps\":[");
            for (int i = 0; i < n; i++)
            {
                if (i > 0) sb.Append(',');
                string name = "", rhs = "";
                double val = double.NaN;
                try
                {
                    var e = NXOpen.Utilities.NXObjectManager.Get(exps[i]) as NXOpen.Expression;
                    if (e != null)
                    {
                        name = e.Name ?? "";
                        rhs = e.RightHandSide ?? "";
                        val = e.Value;
                    }
                    else Log("exp tag " + exps[i] + " not an Expression");
                }
                catch (Exception ee) { Log("exp obj warn: " + ee.Message); }
                sb.Append("{\"tag\":").Append(exps[i])
                  .Append(",\"name\":\"").Append(Esc(name)).Append('"')
                  .Append(",\"rhs\":\"").Append(Esc(rhs)).Append('"');
                if (!double.IsNaN(val))
                    sb.Append(",\"value\":").Append(V3(val));
                if (descs != null && i < descs.Length && descs[i] != null)
                    sb.Append(",\"desc\":\"").Append(Esc(descs[i])).Append('"');
                sb.Append('}');
            }
            sb.Append("]}");
            return sb.ToString();
        }
        catch (Exception e)
        {
            return ErrJson("probe_feat_exps failed: " + e.Message);
        }
    }

    // nx_set_feature_exp <exp_name> <value>  (2026-11-12 shift 19;
    // internal probe alias nx_probe_exp_edit) — UF_MODL_edit_exp
    // ("name=value") + DoUpdate + EvalExp readback; live-pinned on a
    // groove (p2 dia 36->46 rebuilds the groove, rollback on update
    // failure). Mutating: undo-mark rolled back on update failure.
    private static string ProbeExpEdit(string[] parts)
    {
        if (_part == null) return ErrJson("no active part");
        if (parts.Length < 3)
            return ErrJson("usage: nx_probe_exp_edit <exp_name> <value>");
        try
        {
            if (_session == null) _session = Session.GetSession();
            NXOpen.UF.UFSession uf = NXOpen.UF.UFSession.GetUFSession();
            string name = parts[1].Trim();
            double val;
            if (!double.TryParse(parts[2], NumberStyles.Float,
                CultureInfo.InvariantCulture, out val))
                return ErrJson("bad value: " + parts[2]);
            double before = double.NaN;
            try { uf.Modl.EvalExp(name, out before); }
            catch (Exception eb)
            {
                // guard: UF_MODL_edit_exp on an unknown name may silently
                // CREATE a new expression instead of failing - "an error
                // means nothing happened" must hold for this mutating tool
                return ErrJson("unknown expression: " + name
                    + " - pick a p<n> name from nx_list_feature_exps ("
                    + eb.Message + ")");
            }
            var mark = _session.SetUndoMark(
                Session.MarkVisibility.Invisible, "nx_mcp exp_edit");
            uf.Modl.EditExp(name + "=" + val.ToString("0.#############",
                CultureInfo.InvariantCulture));
            int updErrs = 0;
            try { updErrs = _session.UpdateManager.DoUpdate(mark); }
            catch (Exception eu)
            {
                try { _session.UndoToMark(mark, "nx_mcp exp_edit"); } catch { }
                return ErrJson("exp_edit update failed: " + eu.Message);
            }
            if (updErrs != 0)
            {
                try { _session.UndoToMark(mark, "nx_mcp exp_edit"); } catch { }
                return ErrJson("exp_edit update failed for " + updErrs
                    + " object(s) - rolled back");
            }
            double after = double.NaN;
            try { uf.Modl.EvalExp(name, out after); }
            catch (Exception ea) { Log("eval after warn: " + ea.Message); }
            return "{\"ok\":true,\"exp\":\"" + Esc(name)
                + "\",\"before\":" + (double.IsNaN(before) ? "null" : V3(before))
                + ",\"after\":" + (double.IsNaN(after) ? "null" : V3(after))
                + ",\"result\":\"edited " + Esc(name) + "=" + V3(val) + "\"}";
        }
        catch (Exception e)
        {
            return ErrJson("probe_exp_edit failed: " + e.Message);
        }
    }

    private static string ResolveTrimToolSpec(string spec,
        out Tag toolTag, out string toolDesc)
    {
        toolTag = Tag.Null;
        toolDesc = "";
        string name = spec.Trim().ToUpperInvariant();
        if (!name.StartsWith("PLANE_"))
            return "tool must be a PLANE_<n> datum plane id from"
                + " nx_create_datum_plane, got: " + spec
                + " (solid tool bodies are not supported here - use"
                + " nx_subtract to remove a solid's overlap)";
        PlaneFrame fr;
        if (!_planeFrames.TryGetValue(name, out fr))
        {
            string known = _planeFrames.Count > 0
                ? " (registered planes: " + string.Join(", ", new List<string>(_planeFrames.Keys).ToArray()) + ")"
                : " (no datum planes registered in this session)";
            return "unknown plane id: " + spec + " - use a PLANE_<n> from nx_create_datum_plane" + known;
        }
        Point3d org = new Point3d(fr.O[0], fr.O[1], fr.O[2]);
        var m = new Matrix3x3();
        m.Xx = fr.X[0]; m.Xy = fr.X[1]; m.Xz = fr.X[2];
        m.Yx = fr.Y[0]; m.Yy = fr.Y[1]; m.Yz = fr.Y[2];
        m.Zx = fr.Z[0]; m.Zy = fr.Z[1]; m.Zz = fr.Z[2];
        try { toolTag = _part.Datums.CreateFixedDatumPlane(org, m).Tag; }
        catch (Exception e) { return "datum plane tool creation failed: " + e.Message; }
        toolDesc = name;
        return null;
    }

    private static string BbStr(double[] bb)
    {
        return V3(bb[0]) + "," + V3(bb[1]) + "," + V3(bb[2]) + ","
             + V3(bb[3]) + "," + V3(bb[4]) + "," + V3(bb[5]);
    }

    // nx_trim_body <body_id> <PLANE_n|BODY_n> [dir=0|1]
    // Trim away the material of the target on ONE side of the tool (切料头/
    // 切断). Tool is a registered datum plane (dir= refers to its stored
    // frame Z normal) or a solid body. UF_MODL_trim_body route - the same
    // UF family as the shipped unite/subtract, which never showed the
    // suppressed-feature corruption the .NET BooleanBuilder did. Response
    // carries bbox before/after + volume readback; "no effect" is an
    // explicit error, never a silent success. dir= side semantics pinned by
    // live test work/test_trimsplit_live_20261111.py.
    private static string TrimBodyCmd(string[] parts)
    {
        if (parts.Length < 3)
            return ErrJson("usage: nx_trim_body <body_id> <PLANE_n|BODY_n> [dir=0|1]");
        if (_part == null) return ErrJson("no active part");
        Body target;
        try { target = ResolveBodyStrict(parts[1], "target"); }
        catch (Exception e) { return ErrJson(e.Message); }
        int dir = 0;
        for (int i = 3; i < parts.Length; i++)
        {
            if (parts[i] == "dir=0") dir = 0;
            else if (parts[i] == "dir=1") dir = 1;
            else return ErrJson("unknown option: " + parts[i] + " (dir=0|1)");
        }
        Tag toolTag; string toolDesc;
        string terr = ResolveTrimToolSpec(parts[2], out toolTag, out toolDesc);
        if (terr != null) return ErrJson(terr);
        try
        {
            if (_session == null) _session = Session.GetSession();
            NXOpen.UF.UFSession uf = NXOpen.UF.UFSession.GetUFSession();
            double[] bbBefore = new double[6];
            uf.Modl.AskBoundingBox(target.Tag, bbBefore);
            double volBefore = SolidsVolume(new Body[] { target });
            var mark = _session.SetUndoMark(
                Session.MarkVisibility.Invisible, "nx_mcp trim_body");
            Tag trimFeat;
            try { uf.Modl.TrimBody(target.Tag, toolTag, dir, out trimFeat); }
            catch (Exception e) { return ErrJson("trim[UF] failed: " + e.Message); }
            int updErrs = 0;
            try { updErrs = _session.UpdateManager.DoUpdate(mark); }
            catch (Exception eu) { Log("trim update warn: " + eu.Message); }
            if (updErrs != 0) Log("trim update warn: " + updErrs + " failed object(s)");
            // The target tag normally survives a trim (the feature is applied
            // to the body); fall back to the first solid that still has
            // faces so the registry id keeps pointing at live geometry
            // either way (same guard as Unite).
            Body result = null;
            try { if (target.GetFaces().Length > 0) result = target; } catch { }
            if (result == null)
            {
                foreach (Body b in _part.Bodies.ToArray())
                {
                    if (!b.IsSolidBody) continue;
                    try { if (b.GetFaces().Length > 0) { result = b; break; } }
                    catch { }
                }
            }
            if (result == null)
                return ErrJson("trim produced no readable body");
            RegisterBody(parts[1], result);
            double[] bbAfter = new double[6];
            uf.Modl.AskBoundingBox(result.Tag, bbAfter);
            double volAfter = SolidsVolume(new Body[] { result });
            double bbDelta = 0.0;
            for (int i = 0; i < 6; i++)
                bbDelta = Math.Max(bbDelta, Math.Abs(bbAfter[i] - bbBefore[i]));
            bool noEffect = bbDelta <= 1e-6
                && Math.Abs(volAfter - volBefore) <= Math.Max(1e-6, volBefore * 1e-9);
            if (noEffect)
                return ErrJson("trim had no effect (bbox and volume unchanged)"
                    + " - wrong dir= side or tool does not intersect the body"
                    + " (dir=" + dir + " tool=" + toolDesc + ")");
            return OkJson("body_id", parts[1],
                "trimmed " + parts[1] + " with " + toolDesc + " dir=" + dir
                + ", volume " + V3(volBefore) + "->" + V3(volAfter) + " mm3"
                + ", bbox [" + BbStr(bbBefore) + "] -> [" + BbStr(bbAfter) + "]");
        }
        catch (Exception e)
        {
            return ErrJson("trim_body failed: " + e.Message);
        }
    }

    // nx_split_body <body_id> <PLANE_n>
    // Split (拆件): cut the target into the pieces on both sides of the
    // plane and keep them all (GUI 拆分体 plane route, no material loss).
    // Live 2026-11-11: UF split with a SOLID cutter runs in carve mode
    // (subtracts the intersection, counts remainder pieces - silent
    // material loss), so solid cutters are rejected here; removal work
    // belongs to nx_subtract. Every result piece registers as a fresh
    // BODY_<n> and the original id is dropped so it can never alias one
    // half (same registry hygiene as the subtract result-tag lesson).
    private static string SplitBodyCmd(string[] parts)
    {
        if (parts.Length < 3)
            return ErrJson("usage: nx_split_body <body_id> <PLANE_n>");
        if (_part == null) return ErrJson("no active part");
        Body target;
        try { target = ResolveBodyStrict(parts[1], "target"); }
        catch (Exception e) { return ErrJson(e.Message); }
        if (parts.Length > 3)
            return ErrJson("unknown option: " + parts[3] + " (nx_split_body takes no options)");
        Tag toolTag; string toolDesc;
        string terr = ResolveTrimToolSpec(parts[2], out toolTag, out toolDesc);
        if (terr != null) return ErrJson(terr);
        try
        {
            if (_session == null) _session = Session.GetSession();
            NXOpen.UF.UFSession uf = NXOpen.UF.UFSession.GetUFSession();
            var mark = _session.SetUndoMark(
                Session.MarkVisibility.Invisible, "nx_mcp split_body");
            int nRes = 0;
            Tag[] resTags = null;
            try
            {
                uf.Modl.SplitBody(1, new Tag[] { target.Tag }, toolTag,
                    out nRes, out resTags);
            }
            catch (Exception e)
            {
                // native failure path: UF throws before mutating, but roll
                // the mark back anyway so no partial state can leak
                try { _session.UndoToMark(mark, "nx_mcp split_body"); }
                catch (Exception eu2) { Log("split rollback warn: " + eu2.Message); }
                return ErrJson("split[UF] failed: " + e.Message);
            }
            int updErrs = 0;
            try { updErrs = _session.UpdateManager.DoUpdate(mark); }
            catch (Exception eu) { Log("split update warn: " + eu.Message); }
            if (updErrs != 0) Log("split update warn: " + updErrs + " failed object(s)");
            if (nRes < 2)
            {
                // Defensive rollback: any "success" that is not a real
                // 2+ piece split must not leave a mutated model behind.
                try { _session.UndoToMark(mark, "nx_mcp split_body"); }
                catch (Exception eu2) { Log("split rollback warn: " + eu2.Message); }
                return ErrJson("split produced " + nRes + " body(ies) - the"
                    + " plane does not cross the target (tool=" + toolDesc
                    + "); rolled back");
            }
            // map result tags to bodies (same scan as Subtract)
            List<Body> results = new List<Body>();
            foreach (Tag rt in resTags)
            {
                foreach (Body b in _part.Bodies.ToArray())
                    if (b.Tag.Equals(rt)) { results.Add(b); break; }
            }
            if (results.Count < 2)
            {
                try { _session.UndoToMark(mark, "nx_mcp split_body"); }
                catch (Exception eu2) { Log("split rollback warn: " + eu2.Message); }
                return ErrJson("split results not readable ("
                    + results.Count + "/" + nRes + "); rolled back");
            }
            // Registry hygiene: the original id must not alias one of the
            // halves - drop it and register every piece fresh.
            _bodies.Remove(parts[1]);
            List<string> newIds = new List<string>();
            string msg = "";
            foreach (Body rb in results)
            {
                _bodyCounter++;
                string rid = "BODY_" + _bodyCounter;
                RegisterBody(rid, rb);
                newIds.Add(rid);
                double v = SolidsVolume(new Body[] { rb });
                msg += rid + " volume=" + v.ToString("R", CultureInfo.InvariantCulture) + " mm3; ";
            }
            return OkJsonList("body_ids", newIds,
                "split " + parts[1] + " with " + toolDesc + " into "
                + results.Count + " bodies: " + msg);
        }
        catch (Exception e)
        {
            return ErrJson("split_body failed: " + e.Message);
        }
    }

    private static string FitView()
    {
        if (_session == null) _session = Session.GetSession();
        try { _session.Parts.Work.Views.WorkView.Fit(); } catch { }
        return OkJson("view fitted");
    }

    // nx_export_iges <path> — IGES export via DexManager (IgesCreator),
    // the same in-process Commit() route as nx_export_step (2026-11-06).
    // Legacy CAM/CMM systems still ask for IGES; solids only, settings file
    // from the install's IGES/igesexport.def when UGII_BASE_DIR is set.
    private static string ExportIges(string[] parts)
    {
        if (parts.Length < 2) return ErrJson("usage: nx_export_iges <path>");
        if (_part == null) return ErrJson("no active part");
        string igesPath = parts[1];
        if (File.Exists(igesPath)) { try { File.Delete(igesPath); } catch { } }
        if (_session == null) _session = Session.GetSession();
        var creator = _session.DexManager.CreateIgesCreator();
        try
        {
            creator.OutputFile = igesPath;
            creator.InputFile = _partPath;
            creator.ObjectTypes.Solids = true;
            string baseDir = Environment.GetEnvironmentVariable("UGII_BASE_DIR");
            if (!string.IsNullOrEmpty(baseDir))
            {
                string settings = Path.Combine(baseDir, "IGES", "igesexport.def");
                if (File.Exists(settings)) creator.SettingsFile = settings;
            }
            creator.Commit();
        }
        finally
        {
            try { creator.Destroy(); } catch { }
        }
        if (File.Exists(igesPath))
            return OkJson("iges", igesPath, "exported IGES " + new FileInfo(igesPath).Length + " bytes");
        return OkJson("iges", igesPath, "commit ok (file not found yet - IGES translator may lag)");
    }

    private static string ExportStep(string[] parts)
    {
        if (parts.Length < 2) return ErrJson("usage: nx_export_step <path>");
        if (_part == null) return ErrJson("no active part");
        string stepPath = parts[1];
        if (File.Exists(stepPath)) { try { File.Delete(stepPath); } catch { } }
        if (_session == null) _session = Session.GetSession();
        var creator = _session.DexManager.CreateStepCreator();
        try
        {
            creator.OutputFile = stepPath;
            creator.InputFile = _partPath;
            creator.ObjectTypes.Solids = true;
            creator.ExportAs = StepCreator.ExportAsOption.Ap214;
            string baseDir = Environment.GetEnvironmentVariable("UGII_BASE_DIR");
            if (!string.IsNullOrEmpty(baseDir))
            {
                string settings = Path.Combine(baseDir, "STEP214UG", "ugstep214.def");
                if (File.Exists(settings)) creator.SettingsFile = settings;
            }
            creator.Commit();
        }
        finally
        {
            try { creator.Destroy(); } catch { }
        }
        return OkJson("step", stepPath, "exported AP214");
    }

    // ---- composite acceptance part ------------------------------------
    private static string BuildPlateTest()
    {
        string ws = Environment.GetEnvironmentVariable("NX_MCP_WORKSPACE") ?? "";
        if (string.IsNullOrEmpty(ws))
            ws = Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.UserProfile), "NX_MCP_WORKSPACE");
        string prtPath = Path.Combine(ws, "loader_plate_demo.prt");
        string stepPath = Path.Combine(ws, "loader_plate_demo.step");

        // 1. part
        string cr = CreatePart(new string[] { "nx_create_part", prtPath });
        if (cr.Contains("\"ok\":false")) return cr;

        // 2. base plate 120x80x12
        string skB = CreateSketch(new string[] { "nx_create_sketch", "XY" });
        string skBId = ExtractId(skB, "sketch_id");
        SketchRectangle(new string[] { "nx_sketch_rectangle", skBId, "0", "0", "120", "80" });
        FinishSketch(new string[] { "nx_finish_sketch", skBId });
        string exB = Extrude(new string[] { "nx_extrude", skBId, "12" });
        if (exB.Contains("\"ok\":false")) return exB;
        string bodyId = ExtractId(exB, "body_id");

        // 3. boss 30x20 (circle dia 30, extrude 20 starting at z=12, unite)
        string skT = CreateSketch(new string[] { "nx_create_sketch", "XY" });
        string skTId = ExtractId(skT, "sketch_id");
        SketchCircle(new string[] { "nx_sketch_circle", skTId, "0", "0", "30" });
        FinishSketch(new string[] { "nx_finish_sketch", skTId });
        string exT = Extrude(new string[] { "nx_extrude", skTId, "20", "0", "12", "create", bodyId });
        if (exT.Contains("\"ok\":false")) return exT;
        string bodyId2 = ExtractId(exT, "body_id");

        // 4. center hole 12 through (32)
        string skH1 = CreateSketch(new string[] { "nx_create_sketch", "XY" });
        string skH1Id = ExtractId(skH1, "sketch_id");
        SketchCircle(new string[] { "nx_sketch_circle", skH1Id, "0", "0", "12" });
        FinishSketch(new string[] { "nx_finish_sketch", skH1Id });
        string exH1 = Extrude(new string[] { "nx_extrude", skH1Id, "32", "0", "0", "subtract", bodyId2 });
        if (exH1.Contains("\"ok\":false")) return exH1;

        // 5. two 10 holes at (+-40, 0) through plate (12)
        string skH2 = CreateSketch(new string[] { "nx_create_sketch", "XY" });
        string skH2Id = ExtractId(skH2, "sketch_id");
        SketchCircle(new string[] { "nx_sketch_circle", skH2Id, "-40", "0", "10" });
        SketchCircle(new string[] { "nx_sketch_circle", skH2Id, "40", "0", "10" });
        FinishSketch(new string[] { "nx_finish_sketch", skH2Id });
        string exH2 = Extrude(new string[] { "nx_extrude", skH2Id, "12", "0", "0", "subtract", bodyId2 });
        if (exH2.Contains("\"ok\":false")) return exH2;

        // 6. slot 40x12: middle rect 28x12 + two 12 circles at (+-14,0)
        string skS = CreateSketch(new string[] { "nx_create_sketch", "XY" });
        string skSId = ExtractId(skS, "sketch_id");
        SketchRectangle(new string[] { "nx_sketch_rectangle", skSId, "0", "0", "28", "12" });
        SketchCircle(new string[] { "nx_sketch_circle", skSId, "-14", "0", "12" });
        SketchCircle(new string[] { "nx_sketch_circle", skSId, "14", "0", "12" });
        FinishSketch(new string[] { "nx_finish_sketch", skSId });
        string exS = Extrude(new string[] { "nx_extrude", skSId, "12", "0", "0", "subtract", bodyId2 });
        if (exS.Contains("\"ok\":false")) return exS;

        // 7. blend R8 (tolerant all edges), 8. blend R3, 9. chamfer C2
        int b8 = 0, b3 = 0, c2 = 0;
        try { b8 = BlendChamfer(_bodies[bodyId2], 8.0, null, true); } catch { }
        try { b3 = BlendChamfer(_bodies[bodyId2], 3.0, null, true); } catch { }
        try { c2 = BlendChamfer(_bodies[bodyId2], 2.0, null, false); } catch { }

        // 10. save + export
        SavePart();
        string exStep = ExportStep(new string[] { "nx_export_step", stepPath });

        return "{\"ok\":true,\"result\":\"plate test built\"," +
               "\"part\":\"" + Esc(prtPath) + "\"," +
               "\"step\":\"" + Esc(stepPath) + "\"," +
               "\"blend8\":" + b8 + ",\"blend3\":" + b3 + ",\"chamfer2\":" + c2 + "}";
    }

    // ---- helpers -------------------------------------------------------
    private static Sketch GetSketch(string id)
    {
        Sketch sk;
        if (!_sketches.TryGetValue(id, out sk)) throw new Exception("unknown sketch_id: " + id);
        return sk;
    }

    // Resolves a body by its MCP id (from _bodies) or falls back to the first
    // solid body in the work part. This lets edge_blend/chamfer/hole work on
    // parts that were opened (not created) by the loader, where _bodies is empty.
    // Registry write + persistent name. Naming the body with its registry
    // id makes RegisterExistingBodies (nx_open_part / nx_create_wave_link)
    // find the SAME id again after save/reopen - without it the old ids die
    // with the session and a stale "BODY_1" wrapper silently unites wrong
    // geometry (caught live 2026-11-11: tool consumed, zero volume added).
    private static void RegisterBody(string bid, Body b)
    {
        _bodies[bid] = b;
        try { b.SetName(bid); } catch { }
    }

    private static Body GetBody(string id)
    {
        if (!string.IsNullOrEmpty(id))
        {
            Body b;
            if (_bodies.TryGetValue(id, out b)) return b;
        }
        Body[] all = _part.Bodies.ToArray();
        foreach (Body b in all) if (b.IsSolidBody) return b;
        if (all.Length > 0) return all[0];
        throw new Exception("no body in work part");
    }

    private static double D(string s)
    {
        return double.Parse(s, CultureInfo.InvariantCulture);
    }

    private static int[] ParseIndices(string csv)
    {
        string[] t = csv.Split(',');
        int[] r = new int[t.Length];
        for (int i = 0; i < t.Length; i++) r[i] = int.Parse(t[i], CultureInfo.InvariantCulture);
        return r;
    }

    private static string ExtractId(string json, string key)
    {
        string needle = "\"" + key + "\":\"";
        int i = json.IndexOf(needle, StringComparison.Ordinal);
        if (i < 0) throw new Exception("missing " + key + " in " + json);
        int s = i + needle.Length;
        int e = json.IndexOf('"', s);
        return json.Substring(s, e - s);
    }

    private static string GetSketchPlaneName(string id)
    {
        string plane;
        if (_sketchPlanes.TryGetValue(id, out plane)) return plane;
        return "XY";
    }

    private static Point3d SketchPoint(string sketchId, double u, double v)
    {
        return FramePoint(FrameOf(sketchId), u, v);
    }

    // The frame a sketch draws in: datum-plane sketches use the exact frame
    // stored at creation, principal-plane sketches (and external/unregistered
    // ids, which historically drew on XY) use the canonical principal frames.
    private static PlaneFrame FrameOf(string sketchId)
    {
        PlaneFrame fr;
        if (_sketchFrames.TryGetValue(sketchId, out fr)) return fr;
        return CanonicalFrame(GetSketchPlaneName(sketchId));
    }

    private static Point3d FramePoint(PlaneFrame fr, double u, double v)
    {
        return new Point3d(
            fr.O[0] + u * fr.X[0] + v * fr.Y[0],
            fr.O[1] + u * fr.X[1] + v * fr.Y[1],
            fr.O[2] + u * fr.X[2] + v * fr.Y[2]);
    }

    private static Vector3d FrameVector(PlaneFrame fr, double u, double v)
    {
        return new Vector3d(
            u * fr.X[0] + v * fr.Y[0],
            u * fr.X[1] + v * fr.Y[1],
            u * fr.X[2] + v * fr.Y[2]);
    }

    private static Vector3d FrameExtrudeAxis(string sketchId)
    {
        PlaneFrame fr;
        if (_sketchFrames.TryGetValue(sketchId, out fr))
            return new Vector3d(fr.Ex[0], fr.Ex[1], fr.Ex[2]);
        return SketchExtrudeAxis(GetSketchPlaneName(sketchId));
    }

    // Canonical principal-plane frames - must stay numerically identical to
    // the pre-frame switch mapping (XZ local normal -Y, extrude +Y etc.).
    private static PlaneFrame CanonicalFrame(string plane)
    {
        PlaneFrame f = new PlaneFrame();
        if (plane == "XZ")
        {
            // local x -> +X, local y -> +Z, local normal -> -Y
            f.X = new double[] { 1, 0, 0 };
            f.Y = new double[] { 0, 0, 1 };
            f.Z = new double[] { 0, -1, 0 };
            f.Ex = new double[] { 0, 1, 0 };  // stable user-facing +Y
        }
        else if (plane == "YZ")
        {
            // local x -> +Y, local y -> +Z, local normal -> +X
            f.X = new double[] { 0, 1, 0 };
            f.Y = new double[] { 0, 0, 1 };
            f.Z = new double[] { 1, 0, 0 };
            f.Ex = new double[] { 1, 0, 0 };
        }
        else
        {
            f.X = new double[] { 1, 0, 0 };
            f.Y = new double[] { 0, 1, 0 };
            f.Z = new double[] { 0, 0, 1 };
            f.Ex = new double[] { 0, 0, 1 };
        }
        return f;
    }

    private static Matrix3x3 SketchPlaneMatrix(string plane)
    {
        PlaneFrame f = CanonicalFrame(plane);
        Matrix3x3 m = new Matrix3x3();
        m.Xx = f.X[0]; m.Xy = f.X[1]; m.Xz = f.X[2];
        m.Yx = f.Y[0]; m.Yy = f.Y[1]; m.Yz = f.Y[2];
        m.Zx = f.Z[0]; m.Zy = f.Z[1]; m.Zz = f.Z[2];
        return m;
    }

    private static Vector3d SketchExtrudeAxis(string plane)
    {
        // Stable user-facing default: positive global axis for reverse=false.
        switch (plane)
        {
            case "XZ": return new Vector3d(0.0, 1.0, 0.0);
            case "YZ": return new Vector3d(1.0, 0.0, 0.0);
            default: return new Vector3d(0.0, 0.0, 1.0);
        }
    }

    private static void AddLine(Sketch sk, string sketchId, double x1, double y1, double x2, double y2)
    {
        var curve = _part.Curves.CreateLine(
            SketchPoint(sketchId, x1, y1),
            SketchPoint(sketchId, x2, y2));
        sk.AddGeometry(curve, Sketch.InferConstraintsOption.InferNoConstraints);
    }

    // Explicit model update after a feature commit. Interactive journals
    // wrap every boolean/feature with SetUndoMark + DoUpdate; this loader
    // never did, and NX12 headless occasionally left the new feature
    // PARTIALLY EVALUATED: a full-circle hole ellipse extruded as a 90-deg
    // pie sector (2026-11-11), a hole subtract cutting half its depth, and
    // the 2026-11-06 unite feature stuck "suppressed" with 0-face bodies -
    // one family, one missing update. The mark keeps DoUpdate scoped to the
    // changes since the commit; failures are logged, never fatal.
    private static void UpdateModel(string why)
    {
        try
        {
            if (_session == null) _session = Session.GetSession();
            var mark = _session.SetUndoMark(
                Session.MarkVisibility.Invisible, "nx_mcp update");
            int errs = _session.UpdateManager.DoUpdate(mark);
            if (errs != 0) Log("update warn(" + why + "): " + errs + " failed object(s)");
        }
        catch (Exception e)
        {
            Log("update warn(" + why + "): " + e.Message);
        }
    }

    private static void ExtrudeSketchCore(Sketch sk, double startZ, double endZ,
        BooleanOperation.BooleanType bt, Body target)
    {
        var section = _part.Sections.CreateSection();
        var rule = _part.ScRuleFactory.CreateRuleCurveFeature(new Feature[] { sk.Feature });
        section.AddToSection(
            new SelectionIntentRule[] { rule }, null, null, null,
            new Point3d(0.0, 0.0, 0.0), Section.Mode.Create, false);
        var dir = _part.Directions.CreateDirection(
            new Point3d(0.0, 0.0, 0.0), new Vector3d(0.0, 0.0, 1.0),
            SmartObject.UpdateOption.WithinModeling);
        var b = _part.Features.CreateExtrudeBuilder(null);
        try
        {
            if (_session == null) _session = Session.GetSession();
            var mark = _session.SetUndoMark(
                Session.MarkVisibility.Invisible, "nx_mcp extrude");
            b.Section = section;
            b.Direction = dir;
            b.Limits.StartExtend.Value.RightHandSide = startZ.ToString("0.###", CultureInfo.InvariantCulture);
            b.Limits.EndExtend.Value.RightHandSide = endZ.ToString("0.###", CultureInfo.InvariantCulture);
            b.BooleanOperation.Type = bt;
            if (target != null) b.BooleanOperation.SetTargetBodies(new Body[] { target });
            b.AllowSelfIntersectingSection(true);
            b.CommitFeature();
            int errs = _session.UpdateManager.DoUpdate(mark);
            if (errs != 0) Log("extrude update warn: " + errs + " failed object(s)");
        }
        finally
        {
            b.Destroy();
        }
    }

    private static int BlendChamfer(Body body, double value, int[] indices, bool isBlend)
    {
        Edge[] edges = body.GetEdges();
        int done = 0;
        for (int i = 0; i < edges.Length; i++)
        {
            if (indices != null && Array.IndexOf(indices, i) < 0) continue;
            try
            {
                var col = _part.ScCollectors.CreateCollector();
                var rule = _part.ScRuleFactory.CreateRuleEdgeDumb(new Edge[] { edges[i] });
                col.ReplaceRules(new SelectionIntentRule[] { rule }, false);
                if (isBlend)
                {
                    var b = _part.Features.CreateEdgeBlendBuilder(null);
                    try
                    {
                        b.AddChainset(col, value.ToString("0.###", CultureInfo.InvariantCulture));
                        b.CommitFeature();
                    }
                    finally { b.Destroy(); }
                }
                else
                {
                    var b = _part.Features.CreateChamferBuilder(null);
                    try
                    {
                        b.SmartCollector = col;
                        b.FirstOffset = value.ToString("0.###", CultureInfo.InvariantCulture);
                        b.Option = ChamferBuilder.ChamferOption.SymmetricOffsets;
                        b.CommitFeature();
                    }
                    finally { b.Destroy(); }
                }
                done++;
            }
            catch { }
        }
        return done;
    }

    // ---- legacy create_block (kept) ------------------------------------
    private static string CreateBlock(string[] parts)
    {
        if (parts.Length < 4) return ErrJson("usage: create_block W H D");
        double w = D(parts[1]), h = D(parts[2]), d = D(parts[3]);
        string ws = Environment.GetEnvironmentVariable("NX_MCP_WORKSPACE") ?? "";
        string partName = string.IsNullOrEmpty(ws)
            ? "nx_mcp_block.prt"
            : Path.Combine(ws, "nx_mcp_block.prt");
        string cr = CreatePart(new string[] { "nx_create_part", partName });
        if (cr.Contains("\"ok\":false")) return cr;

        string sk = CreateSketch(new string[] { "nx_create_sketch", "XY" });
        string sid = ExtractId(sk, "sketch_id");
        SketchRectangle(new string[] { "nx_sketch_rectangle", sid, "0", "0", w.ToString("0.###", CultureInfo.InvariantCulture), h.ToString("0.###", CultureInfo.InvariantCulture) });
        FinishSketch(new string[] { "nx_finish_sketch", sid });
        string ex = Extrude(new string[] { "nx_extrude", sid, d.ToString("0.###", CultureInfo.InvariantCulture) });
        SavePart();
        return OkJson("block " + w + "x" + h + "x" + d + " saved=" + partName);
    }

    // ---- phase-2: remaining certified tools ----------------------------
    /// Normalise a path so comparisons are not defeated by mixed '/' and '\'.
    private static string NormPath(string p)
    {
        if (string.IsNullOrEmpty(p)) return "";
        return p.Trim().Replace("/", "\\");
    }

    private static void RegisterExistingBodies(NXOpen.Part part)
    {
        if (part == null) return;
        try
        {
            foreach (Body b in part.Bodies.ToArray())
            {
                string bid = "";
                try { bid = b.Name; } catch { }
                if (string.IsNullOrEmpty(bid)) { try { bid = b.JournalIdentifier; } catch { } }
                if (string.IsNullOrEmpty(bid))
                {
                    bid = "BODY_" + (++_bodyCounter);
                    // name it so the NEXT reopen maps the same id back
                    try { b.SetName(bid); } catch { }
                }
                else if (bid.StartsWith("BODY_") && bid.Length > 5)
                {
                    // persisted ids ride again after reopen: keep the counter
                    // above every existing number so fresh bodies never
                    // collide with a reopened "BODY_1" (live-caught
                    // 2026-11-11: the reset counter handed a new extrude the
                    // reopened plate's id and the registry key got clobbered)
                    int n;
                    if (int.TryParse(bid.Substring(5), out n) && n > _bodyCounter)
                        _bodyCounter = n;
                }
                _bodies[bid] = b;
            }
        }
        catch { }
    }

    // ------------------------------------------------------------------
    // WAVE 几何链接器：从上游客体源部件把实体链入当前工作部件（目标件）。
    // 链接类型 = 固定时间戳记（Timestamp），即抓取一份"冻结时刻"的快照，
    // 不再随主模型实时更新——用于"主模型 → 各工序文件"的自上而下设计。
    //   用法: nx_create_wave_link <source_part_path> [body_index]
    // ------------------------------------------------------------------
    private static string CreateWaveLink(string[] parts)
    {
        // 用法: nx_create_wave_link <源主模型> <目标工序件> [body_index] [assoc=1] [x=..] [y=..] [z=..]
        // 源件成为装配根；目标件作为源件的下游组件被链入（NX WAVE 要求"下游"结构）。
        // x=/y=/z= 为链入几何的摆放偏移（mm），用于"不同位置链出不同工序件"。
        if (parts.Length < 3) return ErrJson("usage: nx_create_wave_link <source_master> <target_part> [body_index] [assoc=1] [x=0] [y=0] [z=0]");
        if (_session == null) _session = Session.GetSession();

        string srcPath = parts[1];
        string tgtPath = parts[2];
        if (!File.Exists(srcPath)) return ErrJson("source part not found: " + srcPath);
        if (string.Equals(NormPath(srcPath), NormPath(tgtPath), StringComparison.OrdinalIgnoreCase))
            return ErrJson("source and target are the same file");

        // 参数解析（token 式，向后兼容旧的位置式写法）：
        //   [body_index]            纯数字（仅第 4 个 token 位置生效）
        //   [assoc=1]               关联链接（默认 0 = 固定时间戳记/提取几何）
        //   [x=10] [y=5] [z=-3]     链入几何的摆放偏移（对链接体施加变换）
        int bodyIdx = 0;
        bool assoc = false;
        double placeX = 0.0, placeY = 0.0, placeZ = 0.0;
        for (int i = 3; i < parts.Length; i++)
        {
            string t = parts[i];
            if (t.StartsWith("assoc=", StringComparison.OrdinalIgnoreCase))
                assoc = (t.Substring(6) == "1");
            else if (t.StartsWith("x=", StringComparison.OrdinalIgnoreCase))
                placeX = D(t.Substring(2));
            else if (t.StartsWith("y=", StringComparison.OrdinalIgnoreCase))
                placeY = D(t.Substring(2));
            else if (t.StartsWith("z=", StringComparison.OrdinalIgnoreCase))
                placeZ = D(t.Substring(2));
            else if (i == 3 || (i == 4 && t == "1" && !assoc))
            {
                // i==3: 旧的 [body_index] 位置；i==4 的裸 "1": 旧的 [assoc=1] 位置
                if (!(i == 4 && t == "1")) { try { bodyIdx = int.Parse(t, CultureInfo.InvariantCulture); } catch { bodyIdx = 0; } }
                else assoc = true;
            }
        }
        bool extractAs = !assoc;
        bool hasPlacement = (placeX != 0.0 || placeY != 0.0 || placeZ != 0.0);

        try
        {
            // 1) 打开源件（主模型），作为装配根
            NXOpen.Part sourcePart = null;
            string want = NormPath(srcPath);
            foreach (NXOpen.BasePart bp in _session.Parts.ToArray())
            {
                string fp = "";
                try { fp = bp.FullPath; } catch { }
                if (string.IsNullOrEmpty(fp)) continue;
                string have = NormPath(fp);
                if (string.Equals(have, want, StringComparison.OrdinalIgnoreCase) ||
                    string.Equals(Path.GetFileName(have), Path.GetFileName(want), StringComparison.OrdinalIgnoreCase))
                { sourcePart = bp as NXOpen.Part; break; }
            }
            if (sourcePart == null)
            {
                NXOpen.PartLoadStatus st = null;
                try { sourcePart = _session.Parts.OpenBaseDisplay(srcPath, out st) as NXOpen.Part; }
                catch (Exception e) { Log("wave link open source warn: " + e.Message); }
                finally { if (st != null) { try { st.Dispose(); } catch { } } }
            }
            if (sourcePart == null) return ErrJson("could not load source part: " + srcPath);

            // 2) 选源件要链接的实体（默认第一个实体）
            Body[] sbodies = sourcePart.Bodies.ToArray();
            if (sbodies.Length == 0) return ErrJson("source part has no bodies to link");
            Body sourceBody = null;
            if (bodyIdx >= 1 && bodyIdx <= sbodies.Length) sourceBody = sbodies[bodyIdx - 1];
            if (sourceBody == null)
            {
                foreach (Body b in sbodies) if (b.IsSolidBody) { sourceBody = b; break; }
                if (sourceBody == null) sourceBody = sbodies[0];
            }

            // 3) 显示先切到源件（装配根），保证后续 AddComponent 语义正确，
            //    也让"关闭会话中的旧目标件"安全执行
            NXOpen.PartLoadStatus st2 = null;
            try { _session.Parts.SetDisplay(sourcePart, false, false, out st2); }
            catch (Exception e) { Log("wave link setdisplay warn: " + e.Message); }
            finally { if (st2 != null) { try { st2.Dispose(); } catch { } } }

            // 3.5) ⚠️ 源装配里若已挂同名子组件（上次执行的残留——组件引用随
            //      源件保存而永久存在），目标件会以组件身份在会话里，
            //      NewDisplay 对它报"文件已存在"。先卸载这些实例。
            //      （UF_ASSEM_ask_component_data 的 csys 数组必须给 9 元素。）
            NXOpen.UF.UFSession uf = NXOpen.UF.UFSession.GetUFSession();
            try
            {
                NXOpen.Assemblies.Component[] kids =
                    sourcePart.ComponentAssembly.RootComponent.GetChildren();
                Log("wave link child-enum: " + ((kids == null) ? -1 : kids.Length) + " children under root");
                string wantLeaf = Path.GetFileName(tgtPath);
                foreach (NXOpen.Assemblies.Component c in kids)
                {
                    string partName = "", refset = "", inst = "";
                    double[] cOrigin = new double[3];
                    double[] cCsys = new double[9];   // 3x3 矩阵按行展开，必须 9 元素
                    double[,] cXform = new double[4, 4];
                    try
                    {
                        uf.Assem.AskComponentData(c.Tag, out partName, out refset,
                                                  out inst, cOrigin, cCsys, cXform);
                    }
                    catch (Exception ae)
                    {
                        // 坏组件（引用的子文件不存在等）常在这里抛——退回 DisplayName 匹配
                        Log("wave link ask-comp-data warn: " + c.DisplayName + " -> " + ae.Message);
                        partName = "";
                    }
                    bool same = false;
                    if (!string.IsNullOrEmpty(partName))
                        same = string.Equals(NormPath(partName), NormPath(tgtPath), StringComparison.OrdinalIgnoreCase)
                            || string.Equals(Path.GetFileName(partName), wantLeaf, StringComparison.OrdinalIgnoreCase);
                    if (!same)
                    {
                        // DisplayName 形如 "工序_place_A"，或含子件名——兜底比对
                        string dn = "";
                        try { dn = c.DisplayName ?? ""; } catch { }
                        same = (!string.IsNullOrEmpty(dn) &&
                                (dn.IndexOf(wantLeaf, StringComparison.OrdinalIgnoreCase) >= 0
                                 || wantLeaf.IndexOf(dn, StringComparison.OrdinalIgnoreCase) >= 0 && dn.Length > 3));
                    }
                    if (same)
                    {
                        try
                        {
                            uf.Assem.RemoveInstance(c.Tag);
                            Log("wave link removed stale component instance: " + (partName.Length > 0 ? partName : c.DisplayName));
                        }
                        catch (Exception re) { Log("wave link remove-instance warn: " + re.Message); }
                    }
                }
            }
            catch (Exception ce) { Log("wave link child-enum warn: " + ce.Message); }

            // 3.7) 卸载实例后，会话部件表里可能仍挂着同名幽灵部件
            //      （引用的子文件不存在，加载主模型时以占位形式注册）——关掉它们。
            foreach (NXOpen.BasePart bp in _session.Parts.ToArray())
            {
                string nm = "";
                try { nm = bp.Name ?? ""; } catch { }
                string fp = "";
                try { fp = bp.FullPath ?? ""; } catch { }
                string id = string.IsNullOrEmpty(fp) ? nm : fp;
                if (string.IsNullOrEmpty(id)) continue;
                if (id.IndexOf(Path.GetFileNameWithoutExtension(tgtPath), StringComparison.OrdinalIgnoreCase) >= 0)
                {
                    try
                    {
                        bp.Close(NXOpen.BasePart.CloseWholeTree.False,
                                 NXOpen.BasePart.CloseModified.CloseModified, null);
                        Log("wave link closed phantom part: " + id);
                    }
                    catch (Exception ce2) { Log("wave link close-phantom warn: " + id + " -> " + ce2.Message); }
                }
            }

            // 4) 用 UF_ASSEM_create_component_part 直接创建子部件文件并挂为组件。
            //    ⚠️ 不用 NewDisplay：会话部件表里只要登记过同名部件（哪怕只是
            //    组件引用/上次残留），NewDisplay 就报"文件已存在"；
            //    CreateComponentPart 立即在磁盘上建子文件，无此问题。
            if (File.Exists(tgtPath)) { try { File.Delete(tgtPath); } catch (Exception de) { Log("wave link delete warn: " + de.Message); } }
            double[] cOrigin2 = { 0.0, 0.0, 0.0 };
            double[] cCsys2 = { 1.0, 0.0, 0.0, 0.0, 1.0, 0.0 };  // x 方向 + y 方向（6 元素）
            NXOpen.Tag compTag;
            // units：UF_PART_METRIC=1（uf_part_types.h:130；ENGLISH=2）。
            // 传错会造成"根部件与工作部件单位不一致"——实测踩坑。
            uf.Assem.CreateComponentPart(
                sourcePart.Tag, tgtPath, "", "", 1, 0,
                cOrigin2, cCsys2, 0, null, out compTag);
            Log("wave link component part created: comp=" + compTag + " path=" + tgtPath);
            try { _session.ApplicationSwitchImmediate("UG_APP_MODELING"); } catch { }

            // 5) 找到子部件并设为工作部件（下游组件）
            NXOpen.Part targetPart = null;
            NXOpen.NXObject compObj = (NXOpen.NXObject)NXOpen.Utilities.NXObjectManager.Get(compTag);
            NXOpen.Assemblies.Component comp = compObj as NXOpen.Assemblies.Component;
            if (comp != null)
            {
                try { targetPart = comp.Prototype as NXOpen.Part; } catch { }
            }
            if (targetPart == null)
            {
                // 兜底：按路径在会话部件表里找
                foreach (NXOpen.BasePart bp in _session.Parts.ToArray())
                {
                    string fp = "";
                    try { fp = bp.FullPath; } catch { }
                    if (!string.IsNullOrEmpty(fp) &&
                        string.Equals(NormPath(fp), NormPath(tgtPath), StringComparison.OrdinalIgnoreCase))
                    { targetPart = bp as NXOpen.Part; break; }
                }
            }
            if (targetPart == null) return ErrJson("created component but could not resolve its part: " + tgtPath);
            _session.Parts.SetWork(targetPart);

            // 6) 创建 WAVE 链接（固定时间戳记 / 提取几何，可选摆放变换）
            NXOpen.Tag linkedTag;
            // UF_WAVE_create_linked_body:
            //   extractAs=true  -> 固定时间戳记/提取几何（静态、非关联）
            //   extractAs=false -> 关联链接（随主模型更新）
            // 注意：NXOpen.UF 的 .NET 包装器签名是
            //   CreateLinkedBody(Tag body, Tag xform, Tag object_in_part, bool update_at_timestamp, out Tag linked_feature)
            // 与 C 版 UF_WAVE_create_linked_body(target, source, body, extract_as, out) 的参数顺序不同：
            //   body             = 要链接的源实体
            //   xform            = 变换（NULL_TAG 表示原位，不平移）
            //   object_in_part   = 接收链接实体的目标件
            //   update_at_timestamp = extract_as：true=固定时间戳记/提取几何（非关联静态），false=实时关联
            NXOpen.Tag xformTag = NXOpen.Tag.Null;
            if (hasPlacement)
            {
                // ⚠️ 摆放（x=/y=/z=）暂不开放，明确报错优于静默错位。
                //
                // 已走的路（代码保留在下方，翻转 PLACEMENT_ENABLED 即可启用）：
                //   1) UF_WAVE_create_linked_body 的 xform 参数：NXOpen.Xform 与
                //      UF_SO_create_xform_doubles 两种 xform 都报
                //      "传递的第二个参数无效"（NX12 .NET 包装器问题）；
                //   2) 链出后用 UF_MODL_transform_objects 平移链接体：可行，但
                //      4x4 矩阵的行/列主序两种写法未经几何验证（行主序实测把
                //      几何畸变了；列主序因共享管道环境反复中断，未完成验证）。
                //      验证方法：链两件（一个原位、一个 x=100 y=50），用
                //      nx_list_edges 按边长配对比对 midpoint 差应恰为 (100,50,0)。
                return ErrJson("placement (x=/y=/z=) is reserved and not enabled yet; use an in-place link (no x=/y=/z=)");
            }
            const bool PLACEMENT_ENABLED = false;
            if (PLACEMENT_ENABLED && hasPlacement && assoc)
            {
                // 摆放 + 关联链接：关联模式下平移会破坏链接语义，明确拒绝。
                return ErrJson("placement (x=/y=/z=) only supports the default fixed-timestamp link; drop assoc=1");
            }
            uf.Wave.CreateLinkedBody(sourceBody.Tag, xformTag, targetPart.Tag, extractAs, out linkedTag);

            // 摆放（仅提取模式）：对链接体直接施加平移矩阵。
            // UF_MODL_transform_objects 的 4x4 行主序矩阵，平移在第 4 列。
            if (hasPlacement)
            {
                NXOpen.NXObject linkObj = (NXOpen.NXObject)NXOpen.Utilities.NXObjectManager.Get(linkedTag);
                Body linkBody = linkObj as Body;
                if (linkBody == null)
                {
                    try
                    {
                        NXOpen.Features.Feature lf = linkObj as NXOpen.Features.Feature;
                        if (lf != null)
                        {
                            NXOpen.NXObject[] ents = lf.GetEntities();
                            foreach (NXOpen.NXObject e in ents)
                            {
                                Body b = e as Body;
                                if (b != null && b.IsSolidBody) { linkBody = b; break; }
                            }
                        }
                    }
                    catch { }
                }
                if (linkBody != null)
                {
                    // ⚠️ UF 矩阵为【列主序】4x4：平移分量在最后一行。
                    //    （行主序写法会把平移误当旋转轴，几何被畸变——实测踩坑）
                    double[] mx = {
                        1.0, 0.0, 0.0, 0.0,
                        0.0, 1.0, 0.0, 0.0,
                        0.0, 0.0, 1.0, 0.0,
                        placeX, placeY, placeZ, 1.0 };
                    uf.Modl.TransformEntities(1, new NXOpen.Tag[] { linkBody.Tag }, mx);
                    Log("wave link placement applied: " + F(placeX) + "," + F(placeY) + "," + F(placeZ));
                }
            }

            NXOpen.NXObject obj = (NXOpen.NXObject)NXOpen.Utilities.NXObjectManager.Get(linkedTag);
            Body linked = obj as Body;

            // 7) 登记链接实体，并把工作部件状态切到目标件
            _bodyCounter++;
            string newId = "BODY_" + _bodyCounter;
            if (linked != null) RegisterBody(newId, linked);
            _part = targetPart;
            _partPath = targetPart.FullPath;
            RegisterExistingBodies(targetPart);

            string name = (linked != null) ? linked.Name : "(unknown)";
            string placeInfo = hasPlacement
                ? " placement=" + F(placeX) + "," + F(placeY) + "," + F(placeZ)
                : "";
            return OkJson("wave link",
                "body=" + newId + " tag=" + linkedTag.ToString() + " name=" + name +
                " source=" + Path.GetFileName(srcPath) + " target=" + Path.GetFileName(tgtPath) +
                " type=" + (assoc ? "associative" : "timestamp(extract)") + placeInfo,
                "created");
        }
        catch (Exception e)
        {
            Log("wave link error: " + e.ToString());
            return ErrJson("wave link failed: " + e.Message);
        }
    }

    private static string OpenPart(string[] parts)
    {
        if (parts.Length < 2) return ErrJson("usage: nx_open_part <path>");
        string path = parts[1];
        if (!File.Exists(path)) return ErrJson("part file not found: " + path);
        if (_session == null) _session = Session.GetSession();

        // [NX12 fix] Re-opening a part that is ALREADY loaded in this session made
        // NX throw "文件已存在", and every later call then reported stale data from
        // whatever part was still current. An agent routinely re-opens the same
        // drawing, so detect that case and simply switch to the loaded part.
        try
        {
            string want = NormPath(path);
            foreach (NXOpen.BasePart bp in _session.Parts.ToArray())
            {
                string fp = "";
                try { fp = bp.FullPath; } catch { }
                if (string.IsNullOrEmpty(fp)) continue;
                string have = NormPath(fp);

                // The path arriving over the pipe can mix '/' and '\' separators,
                // which makes a raw string comparison miss an already-open part.
                bool hit = string.Equals(have, want, StringComparison.OrdinalIgnoreCase);
                if (!hit)
                {
                    try
                    {
                        hit = string.Equals(
                            Path.GetFileName(have), Path.GetFileName(want),
                            StringComparison.OrdinalIgnoreCase);
                    }
                    catch { }
                }
                if (!hit) continue;

                NXOpen.PartLoadStatus st2 = null;
                try { _session.Parts.SetDisplay(bp, false, false, out st2); } catch { }
                finally { if (st2 != null) { try { st2.Dispose(); } catch { } } }

                NXOpen.Part p2 = _session.Parts.Work;
                if (p2 == null) p2 = bp as NXOpen.Part;
                if (p2 != null)
                {
                    _part = p2;
                    _partPath = p2.FullPath;
                    ResetTaskState();
                    RegisterExistingBodies(p2);
                    return OkJson("part", _partPath, "already open; switched to it");
                }
            }
        }
        catch { }

        NXOpen.PartLoadStatus status = null;
        try
        {
            var opened = _session.Parts.OpenBaseDisplay(path, out status);
            NXOpen.Part part = opened as NXOpen.Part;
            if (part == null) part = _session.Parts.Work;
            _part = part;
            _partPath = part.FullPath;
            ResetTaskState();
            // register existing bodies so GetBody works after nx_open_part
            RegisterExistingBodies(_part);
            string loadNote = EnsureAssemblyChildrenLoaded();
            return OkJson("part", _partPath, "opened" + loadNote);
        }
        finally
        {
            if (status != null) { try { status.Dispose(); } catch { } }
        }
    }

    // Force-load the geometry of every root component. NX loads assembly
    // children structure-only by default, which leaves the assembly with 0
    // bodies (nx_mass_properties: "no solid bodies") and empty drafting
    // views. Returns "" or "; children loaded=n" for the response message.
    private static string EnsureAssemblyChildrenLoaded()
    {
        try
        {
            NXOpen.Assemblies.Component root = _part.ComponentAssembly.RootComponent;
            if (root == null) return "";
            NXOpen.Assemblies.Component[] kids = root.GetChildren();
            if (kids == null || kids.Length == 0) return "";
            NXOpen.UF.UFSession uf = NXOpen.UF.UFSession.GetUFSession();
            int n = 0;
            foreach (NXOpen.Assemblies.Component c in kids)
            {
                if (c == null) continue;
                string cn = "";
                try { cn = c.DisplayName; } catch { }
                // Route 1: UF_ASSEM_ensure_child_loaded (probed 2026-11-06:
                // throws "invalid OM object" on the component tag - kept for
                // reference). Route 2: the component's prototype part
                // LoadFully(), the managed high-level equivalent.
                bool ok1 = false;
                try
                {
                    NXOpen.UF.UFPart.LoadStatus ls;
                    uf.Assem.EnsureChildLoaded(c.Tag, out ls);
                    ok1 = true;
                }
                catch (Exception el)
                {
                    Log("ensure_child_loaded(" + cn + ") failed: " + el.Message);
                }
                if (ok1) { n++; continue; }
                try
                {
                    NXOpen.BasePart proto = c.Prototype as NXOpen.BasePart;
                    if (proto != null)
                    {
                        NXOpen.PartLoadStatus pls = proto.LoadFully();
                        if (pls != null) { try { pls.Dispose(); } catch { } }
                        ok1 = true;
                        Log("prototype loadfully(" + cn + ") ok");
                    }
                }
                catch (Exception el2)
                {
                    Log("prototype loadfully(" + cn + ") failed: " + el2.Message);
                }
                if (ok1) n++;
            }
            return "; children loaded=" + n;
        }
        catch { return ""; }
    }

    private static string ClosePart(string[] parts)
    {
        bool save = parts.Length < 2 || parts[1] != "0";
        if (_part != null && save) SavePart();
        if (_part != null)
        {
            _part.Close(NXOpen.BasePart.CloseWholeTree.False,
                        NXOpen.BasePart.CloseModified.CloseModified, null);
            _part = null;
            _partPath = null;
        }
        ResetTaskState();
        return OkJson("closed part");
    }

    private static string ListObjects(string collection, string kind)
    {
        if (_part == null) return ErrJson("no active part");
        var names = new List<string>();
        try
        {
            if (collection == "Sketches")
            {
                foreach (NXOpen.Sketch o in _part.Sketches)
                {
                    string n = "";
                    try { n = o.Name; } catch { }
                    if (string.IsNullOrEmpty(n)) { try { n = o.JournalIdentifier; } catch { } }
                    names.Add(n);
                }
            }
            else if (collection == "Bodies")
            {
                foreach (NXOpen.Body o in _part.Bodies)
                {
                    string n = "";
                    try { n = o.Name; } catch { }
                    if (string.IsNullOrEmpty(n)) { try { n = o.JournalIdentifier; } catch { } }
                    names.Add(n);
                }
            }
            else if (collection == "Features")
            {
                foreach (NXOpen.Features.Feature o in _part.Features)
                {
                    string n = "";
                    try { n = o.GetFeatureName(); } catch { }
                    if (string.IsNullOrEmpty(n)) { try { n = o.JournalIdentifier; } catch { } }
                    names.Add(n);
                }
            }
        }
        catch { }
        var sb = new System.Text.StringBuilder();
        sb.Append("{\"ok\":true,\"objects\":[");
        for (int i = 0; i < names.Count; i++)
        {
            if (i > 0) sb.Append(",");
            sb.Append("\"").Append(Esc(names[i])).Append("\"");
        }
        sb.Append("],\"message\":\"Found ").Append(names.Count).Append(" ").Append(kind).Append("(s).\"}");
        return sb.ToString();
    }

    // nx_create_section_view <parent_view_id> <x1> <y1> <x2> <y2> <pos_x> <pos_y> [k=v ...]
    // Simple (straight) section view via UFUN UF_DRAW_create_simple_sxview - the
    // .NET SectionLineBuilder route is deprecated on NX10 and its suggested
    // replacement is a nested type, i.e. a dead end (受阻项调研档案 §3).
    // The cut segment is a line created INSIDE the expanded parent view (a
    // member-view curve) at absolute drawing coordinates, associated through a
    // UFDrf.Object (the .NET wrapper of UF_DRF_object_t; assoc type DwgPos).
    // The new view is placed at (pos_x, pos_y) in drawing coordinates.
    // Optional key=value overrides:
    //   scale=<f>       section view scale (default 1.0)
    //   arrow=<dx,dy>   arrow (viewing) direction in drawing coords
    //                   (default: perpendicular to the cut line, left of x1->x2)
    //   step=<dx,dy>    step direction in drawing coords
    //                   (default: the cut line direction - parallel steps make
    //                   NX fail with "截面线零矢量错误")
    //   name=<token>    name for the created section view
    private static string CreateSectionView(string[] parts)
    {
        if (parts.Length < 8)
            return ErrJson("usage: nx_create_section_view <parent_view_id> <x1> <y1> <x2> <y2> <pos_x> <pos_y>"
                + " [scale=<f>] [arrow=<dx,dy>] [step=<dx,dy>] [name=<token>] (all coords are drawing coords)");
        try
        {
            _session = Session.GetSession();
            if (_part == null) return ErrJson("no active part; run nx_create_part first");
            try { _session.ApplicationSwitchImmediate("UG_APP_DRAFTING"); }
            catch (Exception ea) { Log("app switch warn: " + ea.Message); }

            DrawingSheet sheet;
            DraftingView parent = ResolveViewAnySheet(parts[1].Trim(), out sheet);
            try { sheet.Open(); } catch { }

            double x1 = D(parts[2]), y1 = D(parts[3]);
            double x2 = D(parts[4]), y2 = D(parts[5]);
            double px = D(parts[6]), py = D(parts[7]);
            if (Math.Abs(x2 - x1) < 1e-9 && Math.Abs(y2 - y1) < 1e-9)
                return ErrJson("cut segment is degenerate: (x1,y1) == (x2,y2)");

            // Direction semantics (verified live 2026-11-05): step_dir = the cut
            // line direction, arrow_dir = the viewing direction perpendicular to
            // it. When both point the same way NX fails with "截面线零矢量错误"
            // (their cross product collapses) - that was the whole puzzle.
            double cdx = x2 - x1, cdy = y2 - y1;
            double cn = Math.Sqrt(cdx * cdx + cdy * cdy);
            double sdx = cdx / cn, sdy = cdy / cn;    // step: along the cut line
            double adx = -cdy / cn, ady = cdx / cn;   // arrow: perpendicular, left of x1->x2
            double scale = 1.0;
            string name = "";
            for (int i = 8; i < parts.Length; i++)
            {
                string tok = parts[i].Trim();
                int eq = tok.IndexOf('=');
                if (eq <= 0) continue;
                string k = tok.Substring(0, eq).ToLowerInvariant();
                string v = tok.Substring(eq + 1);
                if (k == "scale")
                {
                    scale = D(v);
                }
                else if (k == "arrow" || k == "step")
                {
                    string[] xy = v.Split(',');
                    if (xy.Length != 2)
                        return ErrJson(k + " must be <dx,dy>, got '" + v + "'");
                    double vx = D(xy[0].Trim()), vy = D(xy[1].Trim());
                    double vn = Math.Sqrt(vx * vx + vy * vy);
                    if (vn < 1e-9) return ErrJson(k + " direction is zero-length");
                    vx /= vn; vy /= vn;
                    if (k == "arrow") { adx = vx; ady = vy; }
                    else { sdx = vx; sdy = vy; }
                }
                else if (k == "name") { name = v; }
            }
            if (scale <= 0.0) return ErrJson("scale must be > 0");

            int before = 0;
            try { before = sheet.GetDraftingViews().Length; } catch { }

            // the cut segment must be a member-view curve of the parent view:
            // expand the view, draw the line at sheet coordinates, then collapse
            // via the application-switch round trip (NX12 has no deactivate call)
            bool activated = false;
            try
            {
                if (!parent.IsActiveForSketching) { parent.ActivateForSketching(); activated = true; }
            }
            catch (Exception ea) { Log("activate warn: " + ea.Message); }

            Tag sxTag = Tag.Null;
            string stage = "cut line";
            try
            {
                NXOpen.Line cutLine = _part.Curves.CreateLine(
                    new Point3d(x1, y1, 0.0), new Point3d(x2, y2, 0.0));
                if (cutLine == null)
                    return ErrJson("failed to create the cut segment line inside the parent view");

                stage = "CreateSimpleSxview";
                var cutObj = new NXOpen.UF.UFDrf.Object();
                cutObj.object_tag = cutLine.Tag;
                cutObj.object_view_tag = parent.Tag;
                cutObj.object_assoc_type = NXOpen.UF.UFDrf.AssocType.DwgPos;
                cutObj.object_assoc_modifier = 0;
                cutObj.object2_tag = Tag.Null;
                cutObj.assoc_dwg_pos = new double[] { (x1 + x2) / 2.0, (y1 + y2) / 2.0 };

                NXOpen.UF.UFSession uf = NXOpen.UF.UFSession.GetUFSession();
                // the .NET wrapper signature is actually strongly typed:
                // CreateSimpleSxview(..., ref UFDrf.Object cut_object, double[] place, out Tag)
                uf.Draw.CreateSimpleSxview(sheet.Tag, scale,
                    new double[] { sdx, sdy, 0.0 }, new double[] { adx, ady, 0.0 },
                    parent.Tag, ref cutObj, new double[] { px, py }, out sxTag);
            }
            catch (Exception ex)
            {
                return ErrJson("create_section_view failed at " + stage + ": " + ex.Message);
            }
            finally
            {
                if (activated)
                {
                    try
                    {
                        _session.ApplicationSwitchImmediate("UG_APP_MODELING");
                        _session.ApplicationSwitchImmediate("UG_APP_DRAFTING");
                    }
                    catch (Exception ea) { Log("app switch back warn: " + ea.Message); }
                }
            }

            if (sxTag == Tag.Null)
                return ErrJson("section view returned a null view tag");
            DraftingView created = null;
            try { created = NXOpen.Utilities.NXObjectManager.Get(sxTag) as DraftingView; }
            catch { }
            if (created == null)
            {
                DraftingView[] viewsNow = sheet.GetDraftingViews();
                if (viewsNow.Length > before) created = viewsNow[viewsNow.Length - 1];
            }
            if (created == null)
                return ErrJson("section view tag did not resolve to a DraftingView");
            if (!string.IsNullOrEmpty(name)) { try { created.SetName(name); } catch { } }
            try { ForceUpdateSheet(sheet); } catch { }

            string id = ""; try { id = created.JournalIdentifier; } catch { }
            int count = 0;
            try { count = sheet.GetDraftingViews().Length; } catch { }
            return "{\"ok\":true,\"view\":\"" + Esc(id)
                + "\",\"result\":\"" + Esc("section view created views=" + count
                    + " (scale " + F(scale) + ", parent '" + parent.Name + "')")
                + "\"}";
        }
        catch (Exception e)
        {
            return ErrJson("create_section_view failed: " + e.Message);
        }
    }

    // nx_add_section_segment <section_view_id> <x1> <y1> <x2> <y2>
    // Stepped section (阶梯剖): adds one more CUT segment to an existing simple
    // section view's section line. NX 12's UF wrapper has no
    // CreateSteppedSxview, but AskSxlineOfSxview + AddSxlineSxseg achieve it:
    // "Adds a segment to a section line, then updates all of its associated
    // section views". The bend between the two cuts is system-generated (same
    // rule the C docs give for create_stepped_sxview). The new cut line is a
    // member-view curve of the PARENT view (retrieved via AskSimpleSxline's
    // pview output), drawn at sheet coordinates like the first cut.
    private static string AddSectionSegment(string[] parts)
    {
        if (parts.Length < 6)
            return ErrJson("usage: nx_add_section_segment <section_view_id> <x1> <y1> <x2> <y2>"
                + " (drawing coordinates)");
        try
        {
            _session = Session.GetSession();
            if (_part == null) return ErrJson("no active part; run nx_create_part first");
            try { _session.ApplicationSwitchImmediate("UG_APP_DRAFTING"); }
            catch (Exception ea) { Log("app switch warn: " + ea.Message); }

            DrawingSheet sheet;
            DraftingView sxview = ResolveViewAnySheet(parts[1].Trim(), out sheet);
            try { sheet.Open(); } catch { }

            double x1 = D(parts[2]), y1 = D(parts[3]);
            double x2 = D(parts[4]), y2 = D(parts[5]);
            if (Math.Abs(x2 - x1) < 1e-9 && Math.Abs(y2 - y1) < 1e-9)
                return ErrJson("cut segment is degenerate: (x1,y1) == (x2,y2)");

            // leg=2 marks the second leg of a REVOLVED section line (旋转剖);
            // leg=1 (default) appends a stepped-section cut segment. The revolved
            // pivot is the shared endpoint of the two legs. rotpt=x,y pins the
            // rotation point with MoveSxlineRotpt; assoc=start puts the segment's
            // association point on the shared (pivot) end instead of the middle.
            NXOpen.UF.UFDraw.SxlineLeg leg = NXOpen.UF.UFDraw.SxlineLeg.SxlineLeg1;
            double rotptX = double.NaN, rotptY = double.NaN;
            double angleDeg = double.NaN;
            bool assocStart = false;
            for (int i = 6; i < parts.Length; i++)
            {
                if (parts[i].StartsWith("leg=", StringComparison.OrdinalIgnoreCase))
                {
                    if (parts[i].Substring(4).Trim() == "2")
                        leg = NXOpen.UF.UFDraw.SxlineLeg.SxlineLeg2;
                }
                else if (parts[i].StartsWith("rotpt=", StringComparison.OrdinalIgnoreCase))
                {
                    string[] rp = parts[i].Substring(6).Split(',');
                    if (rp.Length == 2)
                    {
                        rotptX = D(rp[0]);
                        rotptY = D(rp[1]);
                    }
                }
                else if (parts[i].StartsWith("angle=", StringComparison.OrdinalIgnoreCase))
                {
                    angleDeg = D(parts[i].Substring(6));
                }
                else if (parts[i].StartsWith("assoc=", StringComparison.OrdinalIgnoreCase))
                {
                    assocStart = parts[i].Substring(6).Trim().ToLowerInvariant() == "start";
                }
            }
            bool hasAngle = !double.IsNaN(angleDeg);
            if (leg == NXOpen.UF.UFDraw.SxlineLeg.SxlineLeg2 && !assocStart)
            {
                // a revolved second leg hangs on the pivot end of leg 1
                assocStart = true;
            }

            NXOpen.UF.UFSession uf = NXOpen.UF.UFSession.GetUFSession();

            Tag sxline = Tag.Null;
            try { uf.Draw.AskSxlineOfSxview(sxview.Tag, out sxline); }
            catch (Exception es)
            {
                return ErrJson("view '" + sxview.Name + "' has no section line (not a section view?): " + es.Message);
            }
            if (sxline == Tag.Null)
                return ErrJson("AskSxlineOfSxview returned a null section line");

            // parent view from the simple-sxline query (first Tag output after
            // the two direction arrays; per uf_draw.h UF_DRAW_ask_simple_sxline)
            Tag pviewTag = Tag.Null;
            try
            {
                double[] cutDir = new double[3];
                double[] arrowDir = new double[3];
                int numSegs = 0, numArrows = 0;
                Tag[] segs = null, arrows = null;
                NXOpen.UF.UFDraw.SxlineStatus st;
                uf.Draw.AskSimpleSxline(sxline, cutDir, arrowDir,
                    out pviewTag, out numSegs, out segs, out numArrows, out arrows, out st);
            }
            catch (Exception eq) { Log("ask simple sxline warn: " + eq.Message); }
            if (pviewTag == Tag.Null)
                return ErrJson("could not read the parent view of the section line"
                    + " (revolved/stepped lines are not simple; use their own tools)");
            DraftingView parent = NXOpen.Utilities.NXObjectManager.Get(pviewTag) as DraftingView;
            if (parent == null) return ErrJson("section line parent did not resolve to a DraftingView");

            bool activated = false;
            try
            {
                if (!parent.IsActiveForSketching) { parent.ActivateForSketching(); activated = true; }
            }
            catch (Exception ea) { Log("activate warn: " + ea.Message); }

            Tag segTag = Tag.Null;
            string stage = "cut line";
            try
            {
                NXOpen.Line cutLine = _part.Curves.CreateLine(
                    new Point3d(x1, y1, 0.0), new Point3d(x2, y2, 0.0));
                if (cutLine == null)
                    return ErrJson("failed to create the cut segment line inside the parent view");

                var cutObj = new NXOpen.UF.UFDrf.Object();
                cutObj.object_tag = cutLine.Tag;
                cutObj.object_view_tag = parent.Tag;
                cutObj.object_assoc_type = NXOpen.UF.UFDrf.AssocType.DwgPos;
                cutObj.object_assoc_modifier = 0;
                cutObj.object2_tag = Tag.Null;
                cutObj.assoc_dwg_pos = assocStart
                    ? new double[] { x1, y1 }
                    : new double[] { (x1 + x2) / 2.0, (y1 + y2) / 2.0 };

                if (hasAngle)
                {
                    // Unfolded/revolved angled segment: AddSxseg carries the
                    // segment angle in the SxlineSxsegs struct.
                    stage = "AddSxseg(angle)";
                    var segsDef = new NXOpen.UF.UFDraw.SxlineSxsegs();
                    segsDef.sxseg_type = NXOpen.UF.UFDraw.SxsegType.SxsegCut;
                    segsDef.sxseg_object = new NXOpen.UF.UFDrf.Object[] { cutObj };
                    segsDef.sxseg_angle = angleDeg;
                    uf.Draw.AddSxseg(sxline, ref segsDef, out segTag);
                }
                else
                {
                    stage = "AddSxlineSxseg";
                    uf.Draw.AddSxlineSxseg(sxline, NXOpen.UF.UFDraw.SxsegType.SxsegCut,
                        leg, ref cutObj, out segTag);
                    if (segTag != Tag.Null && !double.IsNaN(rotptX) && !double.IsNaN(rotptY))
                    {
                        // Pin the revolved pivot AFTER the second leg exists:
                        // on a SimpleSxline MoveSxlineRotpt reports "type wrong"
                        // (a simple line has no rotpt); on the two-leg line NX
                        // may accept it and convert the line to revolved.
                        stage = "MoveSxlineRotpt";
                        var rotObj = new NXOpen.UF.UFDrf.Object();
                        rotObj.object_tag = cutLine.Tag;
                        rotObj.object_view_tag = parent.Tag;
                        rotObj.object_assoc_type = NXOpen.UF.UFDrf.AssocType.DwgPos;
                        rotObj.object_assoc_modifier = 0;
                        rotObj.object2_tag = Tag.Null;
                        rotObj.assoc_dwg_pos = new double[] { rotptX, rotptY };
                        uf.Draw.MoveSxlineRotpt(sxline, ref rotObj);
                    }
                }
            }
            catch (Exception ex)
            {
                return ErrJson("add_section_segment failed at " + stage + ": " + ex.Message);
            }
            finally
            {
                if (activated)
                {
                    try
                    {
                        _session.ApplicationSwitchImmediate("UG_APP_MODELING");
                        _session.ApplicationSwitchImmediate("UG_APP_DRAFTING");
                    }
                    catch (Exception ea) { Log("app switch back warn: " + ea.Message); }
                }
            }
            if (segTag == Tag.Null)
                return ErrJson("AddSxlineSxseg returned a null segment tag");
            // Report how the section line evolved (simple -> stepped/revolved):
            // callers need this to confirm a leg=2 segment actually produced a
            // revolved section line instead of silently extending leg 1.
            string sxType = "";
            try
            {
                NXOpen.UF.UFDraw.SxlineType stype;
                uf.Draw.AskSxlineType(sxline, out stype);
                sxType = stype.ToString();
            }
            catch (Exception et) { Log("ask sxline type warn: " + et.Message); }
            try { ForceUpdateSheet(sheet); } catch { }
            return OkJson("segment", segTag.ToString(),
                "cut segment (leg=" + (leg == NXOpen.UF.UFDraw.SxlineLeg.SxlineLeg2 ? "2" : "1")
                + ") added to section line of '" + sxview.Name
                + "'; sxline type now " + (sxType.Length > 0 ? sxType : "unknown")
                + " (bend system-generated; check the updated view)");
        }
        catch (Exception e)
        {
            return ErrJson("add_section_segment failed: " + e.Message);
        }
    }

    // nx_create_auxiliary_view <parent_view_id> <face=BODY_n:f<i>|hinge=dx,dy> <px> <py>
    //                          [scale=<f>] [name=<token>] [flip=1] [arrow=<dx,dy>]
    // Auxiliary view (辅助视图) via the GUI-verified ProjectedViewBuilder route
    // (J4 journal, work/journal_capture/aux_view.cs). The old UFDraw
    // .AddAuxiliaryView route died on "点必须是一个智能点": it wants a SMART
    // hinge line that the NX12 .NET UFSo wrapper cannot create (受阻项 §5).
    // The builder route reveals the hinge line is NOT a line at all:
    //   HingeLine.VectorOption = Hingeline.Defined + HingeLine.SpecifyVector =
    //   a Direction. Journal-proven direction sources:
    //   - model face: CreateDirection(face, Sense.Forward) mapped into the
    //     parent's view space via CreateXformWithView(parent) +
    //     CreateDirection(dir, xform) - the aux view shows the TRUE SHAPE of
    //     the inclined face (斜面实形, the classic process-planning need)
    //   - plain vector: CreateDirection(origin, Vector3d) (journal-proven for
    //     the alignment vector; live 2026-11-12 also accepted as SpecifyVector)
    // Placement.AlignmentVector = viewing direction (hinge normal in sheet
    // space) signed toward the placement point; AlignmentMethod =
    // PerpendicularToHingeLine aligns the new view along it. The sheet-space
    // hinge XY is taken from the mapped direction's XY - exact for base-view
    // parents (Top/Front/... where view space == sheet space), the dominant
    // use case. arrow=<dx,dy> overrides it explicitly.
    private static string CreateAuxiliaryView(string[] parts)
    {
        if (parts.Length < 5)
            return ErrJson("usage: nx_create_auxiliary_view <parent_view_id> <face=BODY_n:f<i>|hinge=dx,dy> <px> <py>"
                + " [scale=<f>] [name=<token>] [flip=1] [arrow=<dx,dy>] (px/py = sheet coords)");
        try
        {
            _session = Session.GetSession();
            if (_part == null) return ErrJson("no active part; run nx_create_part first");
            try { _session.ApplicationSwitchImmediate("UG_APP_DRAFTING"); }
            catch (Exception ea) { Log("app switch warn: " + ea.Message); }

            DrawingSheet sheet;
            DraftingView parent = ResolveViewStrict(parts[1].Trim(), out sheet);
            try { sheet.Open(); } catch { }

            string hingeSpec = parts[2].Trim();
            double px = 0.0, py = 0.0;
            int posFound = 0;
            double scale = 1.0, adx = 0.0, ady = 0.0;
            bool hasArrow = false, flip = false;
            string name = "";
            for (int i = 3; i < parts.Length; i++)
            {
                string tok = parts[i].Trim();
                int eq = tok.IndexOf('=');
                if (eq > 0)
                {
                    string k = tok.Substring(0, eq).ToLowerInvariant();
                    string v = tok.Substring(eq + 1);
                    if (k == "scale") { scale = D(v); }
                    else if (k == "name") { name = v; }
                    else if (k == "flip") { flip = (v == "1" || v.ToLowerInvariant() == "true"); }
                    else if (k == "arrow")
                    {
                        string[] xy = v.Split(',');
                        if (xy.Length != 2)
                            return ErrJson("arrow must be <dx,dy>, got '" + v + "'");
                        adx = D(xy[0].Trim()); ady = D(xy[1].Trim());
                        double an = Math.Sqrt(adx * adx + ady * ady);
                        if (an < 1e-9) return ErrJson("arrow direction is zero-length");
                        adx /= an; ady /= an; hasArrow = true;
                    }
                    // unknown k=v tokens are ignored (forward compat)
                }
                else
                {
                    // positional px / py (options may precede them)
                    if (posFound == 0) px = D(tok);
                    else if (posFound == 1) py = D(tok);
                    posFound++;
                }
            }
            if (posFound < 2)
                return ErrJson("missing placement point: need <px> <py> (sheet coords)");
            if (scale <= 0.0) return ErrJson("scale must be > 0");

            int before = 0;
            try { before = sheet.GetDraftingViews().Length; } catch { }

            // hinge direction: model-space source -> parent view space
            NXOpen.Direction hingeView = null;
            double hdx = 0.0, hdy = 0.0;
            string stage = "hinge direction";
            try
            {
                if (hingeSpec.StartsWith("hinge=", StringComparison.OrdinalIgnoreCase))
                {
                    string[] xy = hingeSpec.Substring(6).Split(',');
                    if (xy.Length != 2)
                        return ErrJson("hinge must be <dx,dy>, got '" + hingeSpec + "'");
                    hdx = D(xy[0].Trim()); hdy = D(xy[1].Trim());
                    double hn = Math.Sqrt(hdx * hdx + hdy * hdy);
                    if (hn < 1e-9) return ErrJson("hinge direction is zero-length");
                    hdx /= hn; hdy /= hn;
                    hingeView = _part.Directions.CreateDirection(
                        new Point3d(0.0, 0.0, 0.0), new Vector3d(hdx, hdy, 0.0),
                        NXOpen.SmartObject.UpdateOption.AfterModeling);
                }
                else if (hingeSpec.StartsWith("face=", StringComparison.OrdinalIgnoreCase))
                {
                    // BODY_n:f<i> -> model face. Live-pinned 2026-11-12: NX
                    // flattens HingeLine.SpecifyVector to its sheet projection,
                    // so the tool delivers an UNFOLDED VIEW perpendicular to the
                    // face normal's sheet projection (elevation family) - the
                    // tilted-face TRUE SHAPE needs a GUI journal (人工操作待办 J8;
                    // Ovt/ProjectedViewOrientation/model-view-reorient all
                    // ignored by NX12 builders, six variants in 受阻项 §5).
                    // The hinge handed to NX = the face's in-plane horizontal
                    // direction n x z = (ny,-nx,0) (the fold line).
                    string spec = hingeSpec.Substring(5).Trim();
                    int ci = spec.IndexOf(':');
                    if (ci < 0 || !spec.Substring(ci + 1).Trim().StartsWith("f", StringComparison.OrdinalIgnoreCase))
                        return ErrJson("face= expects BODY_<n>:f<i>, got '" + hingeSpec + "'");
                    Body body = ResolveBodyStrict(spec.Substring(0, ci), "aux view face");
                    int idx;
                    if (!int.TryParse(spec.Substring(ci + 2), out idx) || idx < 0)
                        return ErrJson("bad face index in '" + hingeSpec + "'");
                    Face[] faces = body.GetFaces();
                    if (idx >= faces.Length)
                        return ErrJson("face index out of range: " + idx + " (" + spec.Substring(0, ci)
                            + " has " + faces.Length + ")");
                    NXOpen.Direction modelDir = _part.Directions.CreateDirection(
                        faces[idx], NXOpen.Sense.Forward,
                        NXOpen.SmartObject.UpdateOption.AfterModeling);
                    Vector3d nm = modelDir.Vector;   // model-space face normal
                    double nx = nm.X, ny = nm.Y, nz = nm.Z;
                    double nl = Math.Sqrt(nx * nx + ny * ny + nz * nz);
                    if (nl < 1e-9) return ErrJson("degenerate face normal");
                    // fold / X direction: in-face + horizontal (n x z); zero when
                    // the face is parallel to the sheet (aux view unnecessary)
                    double fx = ny / nl, fy = -nx / nl;
                    double fl = Math.Sqrt(fx * fx + fy * fy);
                    if (fl < 1e-9)
                        return ErrJson("face is parallel to the sheet "
                            + "- an auxiliary view adds nothing; pick an inclined face");
                    // viewing direction sheet projection for the alignment vector
                    hdx = nx / nl; hdy = ny / nl;
                    if (Math.Sqrt(hdx * hdx + hdy * hdy) < 1e-9)
                        return ErrJson("face normal is perpendicular to the sheet "
                            + "- no in-plane viewing component; pick a differently inclined face");
                    // map the fold direction into the parent view space
                    NXOpen.Xform xform = _part.Xforms.CreateXformWithView(
                        parent, NXOpen.SmartObject.UpdateOption.AfterModeling);
                    NXOpen.Direction foldModel = _part.Directions.CreateDirection(
                        new Point3d(0.0, 0.0, 0.0),
                        new Vector3d(fx / fl, fy / fl, 0.0),
                        NXOpen.SmartObject.UpdateOption.AfterModeling);
                    hingeView = _part.Directions.CreateDirection(
                        foldModel, xform, NXOpen.SmartObject.UpdateOption.AfterModeling);
                }
                else
                {
                    return ErrJson("hinge source must be face=BODY_<n>:f<i> or hinge=<dx,dy>, got '"
                        + hingeSpec + "'");
                }
            }
            catch (Exception eh)
            {
                return ErrJson("create_auxiliary_view failed at " + stage + ": " + eh.Message);
            }

            // alignment vector = hinge normal signed toward the placement point
            double tox = px, toy = py;
            try
            {
                double[] borders = new double[4];
                NXOpen.UF.UFSession.GetUFSession().Draw.AskViewBorders(parent.Tag, borders);
                tox = px - (borders[0] + borders[2]) / 2.0;
                toy = py - (borders[1] + borders[3]) / 2.0;
            }
            catch { }
            double tl = Math.Sqrt(tox * tox + toy * toy);
            if (!hasArrow)
            {
                // perpendiculars of the hinge: (-hdy,hdx) / (hdy,-hdx)
                adx = -hdy; ady = hdx;
                if (tl > 1e-9 && (adx * tox + ady * toy) < 0) { adx = -adx; ady = -ady; }
            }

            DraftingView created = null;
            string route = "builder";
            try
            {
                NXOpen.Drawings.ProjectedViewBuilder pvb =
                    _part.DraftingViews.CreateProjectedViewBuilder(null);
                try
                {
                    pvb.Placement.Associative = true;
                    pvb.Placement.AlignmentMethod =
                        NXOpen.Drawings.ViewPlacementBuilder.Method.PerpendicularToHingeLine;
                    pvb.Placement.AlignmentOption =
                        NXOpen.Drawings.ViewPlacementBuilder.Option.ModelPoint;
                    pvb.Placement.Associative = false;
                    pvb.SecondaryComponents.ObjectType =
                        NXOpen.Drawings.DraftingComponentSelectionBuilder.Geometry.PrimaryGeometry;
                    pvb.Parent.View.Value = parent;
                    try { pvb.Style.ViewStyleBase.PartName = _part.FullPath; } catch { }
                    try
                    {
                        pvb.Style.ViewStyleGeneral.ExtractedEdges =
                            NXOpen.Preferences.GeneralExtractedEdgesOption.Associative;
                    }
                    catch { }
                    pvb.Style.ViewStyleOrientation.HingeLine.VectorOption =
                        NXOpen.Drawings.HingeLineBuilder.Hingeline.Defined;
                    pvb.Style.ViewStyleOrientation.HingeLine.SpecifyVector = hingeView;
                    if (flip)
                        pvb.Style.ViewStyleOrientation.HingeLine.ReverseDirection = true;
                    pvb.Placement.AlignmentVector = _part.Directions.CreateDirection(
                        new Point3d(0.0, 0.0, 0.0), new Vector3d(adx, ady, 0.0),
                        NXOpen.SmartObject.UpdateOption.AfterModeling);
                    Point3d anchor;
                    Point anchorPt = ModelAnchorPoint(out anchor);
                    pvb.Placement.AlignmentPoint.SetValue(anchorPt, parent, anchor);
                    pvb.Placement.AlignmentView.Value = parent;
                    pvb.Placement.Placement.SetValue(null, _part.Views.WorkView,
                        new Point3d(px, py, 0.0));
                    pvb.Commit();
                }
                finally { try { pvb.Destroy(); } catch { } }

                DraftingView[] after = sheet.GetDraftingViews();
                if (after.Length > before) created = after[after.Length - 1];
            }
            catch (Exception eb)
            {
                return ErrJson("create_auxiliary_view failed at builder commit: " + eb.Message);
            }
            if (created == null)
                return ErrJson("auxiliary view commit produced no new view on the sheet");
            if (!string.IsNullOrEmpty(name)) { try { created.SetName(name); } catch { } }
            try { ForceUpdateSheet(sheet); } catch { }

            string id = ""; try { id = created.JournalIdentifier; } catch { }
            int count = 0;
            try { count = sheet.GetDraftingViews().Length; } catch { }
            return OkJson("view", id, "auxiliary view created via " + route
                + " views=" + count + " (hinge " + F(hdx) + "," + F(hdy)
                + " -> placement " + F(adx) + "," + F(ady)
                + (flip ? ", reversed" : "") + ", parent '" + parent.Name + "')");
        }
        catch (Exception e)
        {
            return ErrJson("create_auxiliary_view failed: " + e.Message);
        }
    }

    // nx_create_revolved_section <parent_view_id> <rx> <ry> <x1> <y1> <x2> <y2> <px> <py>
    //                            [scale=<f>] [name=<token>] [type=revolved|half]
    // Revolved section (旋转剖) via the GUI-verified SectionViewBuilder route
    // (J3 journal, work/journal_capture/revolved_section.cs). The UF route is
    // a dead end (no CreateRevolvedSxview; MoveSxlineRotpt rejects any line NX
    // has not already typed as Revolved - the "鸡生蛋死锁" of 受阻项 §7); on
    // the builder the type is just a property:
    //   SectionViewType = SectionLineType.Revolved
    //   SectionLineSegments.RotationPoint = <point>          (the bend centre)
    //   SectionLineSegments.SegmentLocation.AddCutSegment(<leg1 point>)
    //   SectionLineSegments.SegmentLocationForSecondLeg.AddCutSegment(<leg2>)
    // Legs run from the rotation point through each leg point - the two leg
    // rays must not be collinear. Points are plain drawing-space smart points
    // (CreatePoint(Point3d), live 2026-11-12); the journal's member-curve
    // chain (extract xform + view xform) is only needed for legs that must
    // follow model geometry edits. type=half gives 半剖 (SectionLineType.Half,
    // same property - live-pinned same session).
    private static string CreateRevolvedSection(string[] parts)
    {
        if (parts.Length < 10)
            return ErrJson("usage: nx_create_revolved_section <parent_view_id> <rx> <ry> <x1> <y1> <x2> <y2> <px> <py>"
                + " [scale=<f>] [name=<token>] [type=revolved|half] (all coords are drawing coords)");
        try
        {
            _session = Session.GetSession();
            if (_part == null) return ErrJson("no active part; run nx_create_part first");
            try { _session.ApplicationSwitchImmediate("UG_APP_DRAFTING"); }
            catch (Exception ea) { Log("app switch warn: " + ea.Message); }

            DrawingSheet sheet;
            DraftingView parent = ResolveViewStrict(parts[1].Trim(), out sheet);
            try { sheet.Open(); } catch { }

            double rx = D(parts[2]), ry = D(parts[3]);
            double x1 = D(parts[4]), y1 = D(parts[5]);
            double x2 = D(parts[6]), y2 = D(parts[7]);
            double px = D(parts[8]), py = D(parts[9]);
            double scale = 1.0;
            bool half = false;
            string name = "";
            for (int i = 10; i < parts.Length; i++)
            {
                string tok = parts[i].Trim();
                int eq = tok.IndexOf('=');
                if (eq <= 0) continue;
                string k = tok.Substring(0, eq).ToLowerInvariant();
                string v = tok.Substring(eq + 1);
                if (k == "scale") { scale = D(v); }
                else if (k == "name") { name = v; }
                else if (k == "type") { half = (v.Trim().ToLowerInvariant() == "half"); }
            }
            if (scale <= 0.0) return ErrJson("scale must be > 0");

            // leg directions from the rotation point must be non-collinear
            double d1x = x1 - rx, d1y = y1 - ry;
            double d2x = x2 - rx, d2y = y2 - ry;
            double l1 = Math.Sqrt(d1x * d1x + d1y * d1y);
            double l2 = Math.Sqrt(d2x * d2x + d2y * d2y);
            if (l1 < 1e-9 || l2 < 1e-9)
                return ErrJson("a leg point coincides with the rotation point - degenerate revolved section");
            if (Math.Abs(d1x * d2y - d1y * d2x) / (l1 * l2) < 1e-6)
                return ErrJson("the two legs are collinear through the rotation point "
                    + "- a revolved section needs two distinct cut directions");

            // Live-pinned 2026-11-12: RotationPoint stores ABSOLUTE sheet coords,
            // but AddCutSegment plain points are stored as offsets from the
            // PARENT VIEW's drawing reference point (probe: input (231.4,168.5)
            // with ref (176.4,148.5) -> segment anchored at (407.8,317) = ref +
            // input, exactly). Convert leg coords to that space: subtract the
            // parent reference point so the ray rotpt->point hits the requested
            // absolute sheet position.
            double refx = 0.0, refy = 0.0;
            try
            {
                Point3d rp = parent.GetDrawingReferencePoint();
                refx = rp.X; refy = rp.Y;
            }
            catch (Exception er)
            {
                Log("drawing reference point warn: " + er.Message);
            }

            int before = 0;
            try { before = sheet.GetDraftingViews().Length; } catch { }

            DraftingView created = null;
            try
            {
                NXOpen.Drawings.SectionViewBuilder svb =
                    _part.DraftingViews.CreateSectionViewBuilder(null);
                try
                {
                    svb.ViewPlacement.Associative = true;
                    svb.ViewPlacement.AlignmentMethod =
                        NXOpen.Drawings.ViewPlacementBuilder.Method.PerpendicularToHingeLine;
                    svb.ViewPlacement.AlignmentOption =
                        NXOpen.Drawings.ViewPlacementBuilder.Option.ModelPoint;
                    svb.SecondaryComponents.ObjectType =
                        NXOpen.Drawings.DraftingComponentSelectionBuilder.Geometry.PrimaryGeometry;
                    svb.ParentView.View.Value = parent;
                    try { svb.ViewStyle.ViewStyleBase.PartName = _part.FullPath; } catch { }
                    svb.SectionViewType = half
                        ? NXOpen.Drawings.SectionViewBuilder.SectionLineType.Half
                        : NXOpen.Drawings.SectionViewBuilder.SectionLineType.Revolved;
                    svb.ViewStyle.ViewStyleOrientation.HingeLine.Associative = true;
                    svb.ViewPlacement.Associative = false;

                    svb.SectionLineSegments.RotationPoint =
                        _part.Points.CreatePoint(new Point3d(rx, ry, 0.0));
                    svb.SectionLineSegments.SegmentLocation.AddCutSegment(
                        _part.Points.CreatePoint(new Point3d(x1 - refx, y1 - refy, 0.0)));
                    svb.SectionLineSegments.SegmentLocationForSecondLeg.AddCutSegment(
                        _part.Points.CreatePoint(new Point3d(x2 - refx, y2 - refy, 0.0)));

                    Point3d anchor;
                    Point anchorPt = ModelAnchorPoint(out anchor);
                    svb.ViewPlacement.AlignmentPoint.SetValue(anchorPt, parent, anchor);
                    svb.ViewPlacement.AlignmentView.Value = parent;
                    svb.ViewPlacement.Placement.SetValue(null, _part.Views.WorkView,
                        new Point3d(px, py, 0.0));
                    svb.Commit();
                }
                finally { try { svb.Destroy(); } catch { } }

                DraftingView[] after = sheet.GetDraftingViews();
                if (after.Length > before) created = after[after.Length - 1];
            }
            catch (Exception eb)
            {
                return ErrJson("create_revolved_section failed at builder commit: " + eb.Message);
            }
            if (created == null)
                return ErrJson("revolved section commit produced no new view on the sheet");
            if (!string.IsNullOrEmpty(name)) { try { created.SetName(name); } catch { } }
            try { ForceUpdateSheet(sheet); } catch { }

            // section line type readback - must be RevolvedSxline (the whole
            // point of the builder route; the UF route never got past Stepped)
            string sxType = "";
            try
            {
                NXOpen.UF.UFSession uf = NXOpen.UF.UFSession.GetUFSession();
                Tag sxline;
                uf.Draw.AskSxlineOfSxview(created.Tag, out sxline);
                if (sxline != Tag.Null)
                {
                    NXOpen.UF.UFDraw.SxlineType stype;
                    uf.Draw.AskSxlineType(sxline, out stype);
                    sxType = stype.ToString();
                }
            }
            catch (Exception et) { sxType = "readback_failed: " + et.Message; }

            string id = ""; try { id = created.JournalIdentifier; } catch { }
            int count = 0;
            try { count = sheet.GetDraftingViews().Length; } catch { }
            return "{\"ok\":true,\"view\":\"" + Esc(id)
                + "\",\"sxline_type\":\"" + Esc(sxType)
                + "\",\"result\":\"" + Esc((half ? "half" : "revolved") + " section created"
                    + " views=" + count + " (sxline " + sxType + ", rot " + F(rx) + ","
                    + F(ry) + ", parent '" + parent.Name + "')")
                + "\"}";
        }
        catch (Exception e)
        {
            return ErrJson("create_revolved_section failed: " + e.Message);
        }
    }

    // nx_create_id_symbol <type> <x> <y> [size=k] [lower=<token>] [upper text...]
    // ID symbol (球标) - the part-number balloon of assembly process drawings.
    // type: circle|divcir|tri|triup|square|divsqr|hexagon|divhex|quadrant|roundbox|underline
    // Position is sheet coordinates (mm). upper text = all trailing tokens
    // (spaces allowed), lower text via lower=<token> (single token).
    // NXOpen IdSymbolBuilder route (same pattern as CreateRoughness).
    private static string CreateIdSymbol(string[] parts)
    {
        if (parts.Length < 4)
            return ErrJson("usage: nx_create_id_symbol <type> <x> <y> [size=k] [lower=<token>] [upper text...]");
        try
        {
            _session = Session.GetSession();
            if (_part == null) return ErrJson("no active part; run nx_create_part first");
            try { _session.ApplicationSwitchImmediate("UG_APP_DRAFTING"); }
            catch (Exception ea) { Log("app switch warn: " + ea.Message); }

            string typeTok = parts[1].Trim().ToLowerInvariant();
            NXOpen.Annotations.IdSymbolBuilder.SymbolTypes st;
            switch (typeTok)
            {
                case "circle": st = NXOpen.Annotations.IdSymbolBuilder.SymbolTypes.Circle; break;
                case "divcir": st = NXOpen.Annotations.IdSymbolBuilder.SymbolTypes.DividedCircle; break;
                case "tri": st = NXOpen.Annotations.IdSymbolBuilder.SymbolTypes.Triangle; break;
                case "triup": st = NXOpen.Annotations.IdSymbolBuilder.SymbolTypes.TriangleUp; break;
                case "square": st = NXOpen.Annotations.IdSymbolBuilder.SymbolTypes.Square; break;
                case "divsqr": st = NXOpen.Annotations.IdSymbolBuilder.SymbolTypes.DividedSquare; break;
                case "hexagon": st = NXOpen.Annotations.IdSymbolBuilder.SymbolTypes.Hexagon; break;
                case "divhex": st = NXOpen.Annotations.IdSymbolBuilder.SymbolTypes.DividedHexagon; break;
                case "quadrant": st = NXOpen.Annotations.IdSymbolBuilder.SymbolTypes.QuadrantCircle; break;
                case "roundbox": st = NXOpen.Annotations.IdSymbolBuilder.SymbolTypes.RoundedBox; break;
                case "underline": st = NXOpen.Annotations.IdSymbolBuilder.SymbolTypes.Underline; break;
                default:
                    return ErrJson("type must be circle|divcir|tri|triup|square|divsqr|hexagon|divhex|quadrant|roundbox|underline, got '" + typeTok + "'");
            }

            double posx = D(parts[2]);
            double posy = D(parts[3]);
            double size = 10.0;
            string lower = "";
            var upper = new List<string>();
            for (int i = 4; i < parts.Length; i++)
            {
                string tok = parts[i];
                if (tok.StartsWith("size=", StringComparison.OrdinalIgnoreCase) && tok.Length > 5)
                {
                    size = D(tok.Substring(5));
                }
                else if (tok.StartsWith("lower=", StringComparison.OrdinalIgnoreCase))
                {
                    lower = tok.Substring(6);
                }
                else
                {
                    upper.Add(tok);
                }
            }
            string upperText = string.Join(" ", upper.ToArray()).Trim();

            int before = 0;
            try { before = _part.Annotations.IdSymbols.ToArray().Length; } catch { }

            NXOpen.Annotations.IdSymbolBuilder ib =
                _part.Annotations.IdSymbols.CreateIdSymbolBuilder(null);
            string jid = "";
            try
            {
                ib.Type = st;
                ib.Size = size;
                ib.Origin.OriginPoint = new Point3d(posx, posy, 0.0);
                if (upperText.Length > 0) ib.UpperText = upperText;
                if (lower.Length > 0) ib.LowerText = lower;
                NXOpen.Annotations.IdSymbol sym = (NXOpen.Annotations.IdSymbol)ib.Commit();
                try { sym.SetName("MCP_ID_" + typeTok.ToUpperInvariant()); } catch { }
                try { jid = sym.JournalIdentifier; } catch { }
            }
            finally { try { ib.Destroy(); } catch { } }

            int after = 0;
            try { after = _part.Annotations.IdSymbols.ToArray().Length; } catch { }
            if (after <= before)
                return ErrJson("id symbol created nothing (id symbols " + before + " -> " + after + ")");
            try { _part.DrawingSheets.RefreshCurrentSheet(); } catch { }
            return OkJson("id_symbol", jid,
                "id symbol '" + typeTok + "' created (id symbols " + before + " -> " + after
                + (upperText.Length > 0 ? ", text '" + upperText + "'" : "")
                + (lower.Length > 0 ? "/" + lower : "") + ")");
        }
        catch (Exception e)
        {
            return ErrJson("create_id_symbol failed: " + e.Message);
        }
    }

    // nx_create_weld_symbol <type> <size> <x> <y> [side=arrow|other|both]
    //                       [length_pitch=nxp] [tail=none|tail|box]
    //                       [contour=none|convex|flat|concave]
    //                       [finish=none|chipping|grinding|hammering|machining|rolling|peening]
    //                       [std=gb|iso|ansi|din|jis|eskd]
    // Weld symbol (焊接符号) - GB/T 324 / ISO 2553 welding symbols on process
    // drawings. Route (reflection, 2026-11-05):
    //   AnnotationManager.Welds.CreateLineWeldBuilder(null)   (factory on WeldCollection)
    // ArrowSideWeldData / OtherSideWeldData (LineWeldDataBuilder) hold the
    // per-side symbol (WeldSymbolType nested enum), size and length*pitch.
    // Standalone sheet-coordinate placement like the datum/FCF symbols; the
    // counter that moves is Annotations.Welds (WeldCollection.ToArray()).
    // std= switches the part's weld notation standard (enum has Gb, the
    // GB/T 324 Chinese standard, first-class). Chinese type names map Python-side.
    private static string CreateWeldSymbol(string[] parts)
    {
        if (parts.Length < 5)
            return ErrJson("usage: nx_create_weld_symbol <type> <size> <x> <y> "
                + "[side=arrow|other|both] [length_pitch=nxp] [tail=none|tail|box] "
                + "[contour=..] [finish=..] [std=gb|iso|ansi]");
        try
        {
            _session = Session.GetSession();
            if (_part == null) return ErrJson("no active part; run nx_create_part first");
            try { _session.ApplicationSwitchImmediate("UG_APP_DRAFTING"); }
            catch (Exception ea) { Log("app switch warn: " + ea.Message); }

            string typeTok = parts[1].Trim();
            string size = parts[2].Trim();
            double posx = D(parts[3]);
            double posy = D(parts[4]);

            NXOpen.Annotations.LineWeldDataBuilder.WeldSymbolType wsym;
            try
            {
                wsym = (NXOpen.Annotations.LineWeldDataBuilder.WeldSymbolType)
                    Enum.Parse(typeof(NXOpen.Annotations.LineWeldDataBuilder.WeldSymbolType),
                               typeTok, true);
            }
            catch
            {
                return ErrJson("unknown weld type '" + typeTok + "' (e.g. fillet, "
                    + "vbutt, bevelbutt, ubutt, jbutt, squarebutt, plugslot, spot, seam; "
                    + "chinese names are mapped on the python side)");
            }

            string side = "arrow";
            string lenPitch = "";
            string tailTok = "none";
            string contourTok = "";
            string finishTok = "";
            string stdTok = "";
            for (int i = 5; i < parts.Length; i++)
            {
                string t = parts[i];
                if (t.StartsWith("side=", StringComparison.OrdinalIgnoreCase))
                    side = t.Substring(5).Trim().ToLowerInvariant();
                else if (t.StartsWith("length_pitch=", StringComparison.OrdinalIgnoreCase))
                    lenPitch = t.Substring(13).Trim();
                else if (t.StartsWith("tail=", StringComparison.OrdinalIgnoreCase))
                    tailTok = t.Substring(5).Trim().ToLowerInvariant();
                else if (t.StartsWith("contour=", StringComparison.OrdinalIgnoreCase))
                    contourTok = t.Substring(8).Trim();
                else if (t.StartsWith("finish=", StringComparison.OrdinalIgnoreCase))
                    finishTok = t.Substring(7).Trim();
                else if (t.StartsWith("std=", StringComparison.OrdinalIgnoreCase))
                    stdTok = t.Substring(4).Trim();
            }
            if (side != "arrow" && side != "other" && side != "both")
                return ErrJson("side= must be arrow|other|both, got '" + side + "'");

            NXOpen.Annotations.LineWeldDataBuilder.ContourSymbolType contour =
                NXOpen.Annotations.LineWeldDataBuilder.ContourSymbolType.None;
            if (contourTok.Length > 0)
            {
                try
                {
                    contour = (NXOpen.Annotations.LineWeldDataBuilder.ContourSymbolType)
                        Enum.Parse(typeof(NXOpen.Annotations.LineWeldDataBuilder.ContourSymbolType),
                                   contourTok, true);
                }
                catch
                {
                    return ErrJson("unknown contour '" + contourTok + "' (none|convex|flat|concave)");
                }
            }
            NXOpen.Annotations.LineWeldDataBuilder.FinishSymbolType finish =
                NXOpen.Annotations.LineWeldDataBuilder.FinishSymbolType.None;
            if (finishTok.Length > 0)
            {
                try
                {
                    finish = (NXOpen.Annotations.LineWeldDataBuilder.FinishSymbolType)
                        Enum.Parse(typeof(NXOpen.Annotations.LineWeldDataBuilder.FinishSymbolType),
                                   finishTok, true);
                }
                catch
                {
                    return ErrJson("unknown finish '" + finishTok + "' (none|chipping|grinding|"
                        + "hammering|machining|rolling|peening)");
                }
            }
            NXOpen.Annotations.LineWeldBuilder.TailType tail =
                NXOpen.Annotations.LineWeldBuilder.TailType.NoTail;
            if (tailTok == "tail") tail = NXOpen.Annotations.LineWeldBuilder.TailType.Tail;
            else if (tailTok == "box") tail = NXOpen.Annotations.LineWeldBuilder.TailType.Box;
            else if (tailTok != "none")
                return ErrJson("tail= must be none|tail|box, got '" + tailTok + "'");
            if (stdTok.Length > 0)
            {
                try
                {
                    _part.Annotations.WeldStandard =
                        (NXOpen.Annotations.WeldStandard)
                        Enum.Parse(typeof(NXOpen.Annotations.WeldStandard), stdTok, true);
                }
                catch
                {
                    return ErrJson("unknown std '" + stdTok + "' (gb|iso|ansi|din|jis|eskd)");
                }
            }

            int before = 0;
            try { before = _part.Annotations.Welds.ToArray().Length; } catch { }

            NXOpen.Annotations.LineWeldBuilder wb =
                _part.Annotations.Welds.CreateLineWeldBuilder(null);
            string jid = "";
            try
            {
                FillWeldSide(wb.ArrowSideWeldData, wsym, size, lenPitch, contour, finish,
                             side != "other");
                FillWeldSide(wb.OtherSideWeldData, wsym, size, lenPitch, contour, finish,
                             side != "arrow");
                wb.Tail = tail;
                wb.Origin.OriginPoint = new Point3d(posx, posy, 0.0);
                NXOpen.Annotations.LineWeld sym = (NXOpen.Annotations.LineWeld)wb.Commit();
                if (sym != null)
                {
                    try { sym.SetName("MCP_WELD_" + typeTok); } catch { }
                    try { jid = sym.JournalIdentifier; } catch { }
                }
            }
            finally { try { wb.Destroy(); } catch { } }

            int after = 0;
            try { after = _part.Annotations.Welds.ToArray().Length; } catch { }
            if (string.IsNullOrEmpty(jid) && after <= before)
                return ErrJson("weld symbol created nothing (welds " + before + " -> "
                    + after + ", committed object null or untracked)");
            try { _part.DrawingSheets.RefreshCurrentSheet(); } catch { }
            string msg = "weld '" + typeTok + "' " + side + " side" +
                ((lenPitch.Length > 0) ? " length_pitch=" + lenPitch : "") +
                " created (welds " + before + " -> " + after + ")";
            return OkJson("weld", jid, msg);
        }
        catch (Exception e)
        {
            return ErrJson("create_weld_symbol failed: " + e.Message);
        }
    }

    // One side of a line-weld symbol; enabled=false leaves the side empty.
    private static void FillWeldSide(
        NXOpen.Annotations.LineWeldDataBuilder db,
        NXOpen.Annotations.LineWeldDataBuilder.WeldSymbolType wsym,
        string size, string lenPitch,
        NXOpen.Annotations.LineWeldDataBuilder.ContourSymbolType contour,
        NXOpen.Annotations.LineWeldDataBuilder.FinishSymbolType finish,
        bool enabled)
    {
        if (!enabled)
        {
            db.WeldSymbol = NXOpen.Annotations.LineWeldDataBuilder.WeldSymbolType.None;
            return;
        }
        db.WeldSymbol = wsym;
        if (size.Length > 0) { try { db.WeldSize = size; } catch (Exception e) { Log("weld size warn: " + e.Message); } }
        if (lenPitch.Length > 0) { try { db.LengthPitch = lenPitch; } catch (Exception e) { Log("weld length warn: " + e.Message); } }
        try { db.ContourSymbol = contour; } catch (Exception e) { Log("weld contour warn: " + e.Message); }
        try { db.FinishSymbol = finish; } catch (Exception e) { Log("weld finish warn: " + e.Message); }
    }

    // nx_create_symb_thread <body_id> <cyl_face_index> <start_face_index>
    //                       callout=<表内规格> [form=GB193] [length=10]
    //                       [lf=fixed|full] [hand=rh|lh] [internal=0|1]
    //                       [num_starts=1] [method=Cut]
    // Symbolic thread (符号螺纹, GB/T 4459.1) on an ANALYTIC cylindrical
    // face - SOLVED 2026-11-19 shift 43 after 15 days, by combining the
    // F1 ask-back ground truth (GUI thread on _model2) with the official
    // sample UGOPEN/ufd_modl_cre_symb_thread.c and UF_get_fail_message
    // decoding. The wall was NEVER the marshal (34th shift proved the
    // struct image correct); it was THREE semantic layers:
    //   1. HOST FACE TYPE: cyl_face must be a type-16 ANALYTIC cylinder
    //      (UF stock cylinder / boss / revolve). A type-20 extruded side
    //      wall is rejected with "No target solid defined." even with
    //      perfect parameters (live matrix 2026-11-19). The old code
    //      accepted 16/20/24.
    //   2. THREAD TABLE: with a callout set, NX reads major/minor/pitch/
    //      angle from the thread TABLE (header doc) - the callout string
    //      must match a table entry EXACTLY, zh NX12 format is
    //      "M30_X_1.0" (underscore separators); "M30x1.0" or form=Metric
    //      give "Invalid thread table entry." (live).
    //   3. CONSTANTS (uf_modl_types.h:144-151): FIXED_LENGTH=0,
    //      FULL_THREAD=1, RIGHT_HAND=1, LEFT_HAND=2 - the old code passed
    //      length_flag=4/2 and hand=0/1, all invalid (the ten-variant
    //      probe never tried length_flag=0, the GUI's own value).
    // Route: native P/Invoke UF_MODL_create_symb_thread with our own 0x88
    // layout (SymbThreadCreateRaw, proven by the successful replay
    // matrix), NOT the .NET wrapper. Verification: native ask roundtrip
    // (cyl/start/callout read-back) + feature-count check; a ret!=0
    // carries the UF_get_fail_message text plus the two live-known
    // causes ("Invalid thread table entry." / "Threads overlapped.").
    private static string CreateSymbThreadCmd(string[] parts)
    {
        if (_part == null) return ErrJson("no active part");
        if (parts.Length < 5)
            return ErrJson("usage: nx_create_symb_thread <body_id> <cyl_face_index> "
                + "<start_face_index> callout=<表内规格> [form=GB193] "
                + "[length=10] [lf=fixed|full] [hand=rh|lh] [internal=0|1] "
                + "[num_starts=1] [method=Cut] - the cylinder MUST be a type-16 "
                + "analytic face (nx_create_stock / nx_revolve hosts; an extruded "
                + "side wall is type 20 and NX rejects it)");
        try
        {
            _session = Session.GetSession();
            if (_part == null) return ErrJson("no active part; run nx_create_part first");
            try { _session.ApplicationSwitchImmediate("UG_APP_MODELING"); }
            catch (Exception ea) { Log("app switch warn: " + ea.Message); }

            Body body = GetBody(parts[1]);
            Face[] faces = body.GetFaces();
            int cylIdx, stIdx;
            if (!int.TryParse(parts[2], out cylIdx) || cylIdx < 0 || cylIdx >= faces.Length)
                return ErrJson("cyl_face_index out of range (0.." + (faces.Length - 1) + ")");
            if (!int.TryParse(parts[3], out stIdx) || stIdx < 0 || stIdx >= faces.Length)
                return ErrJson("start_face_index out of range (0.." + (faces.Length - 1) + ")");

            string callout = "", form = "GB193", lenStr = "";
            string method = "Cut";
            int lf = -1, hand = 1, internalFlag = 0, numStarts = 1;
            for (int i = 4; i < parts.Length; i++)
            {
                string t = parts[i];
                int eq = t.IndexOf('=');
                if (eq <= 0) continue;
                string key = t.Substring(0, eq).ToLowerInvariant();
                string val = t.Substring(eq + 1).Trim();
                switch (key)
                {
                    case "callout": callout = val; break;
                    case "form": form = val; break;
                    case "length": lenStr = val; break;
                    case "lf": lf = (val.ToLowerInvariant().StartsWith("full")) ? 1 : 0; break;
                    case "hand": hand = (val.ToLowerInvariant().StartsWith("l")) ? 2 : 1; break;
                    case "internal": internalFlag = (val == "1") ? 1 : 0; break;
                    case "num_starts":
                        if (!int.TryParse(val, out numStarts) || numStarts < 1)
                            return ErrJson("num_starts must be >= 1, got " + val);
                        break;
                    case "method": method = val; break;
                }
            }
            if (callout.Length == 0)
                return ErrJson("callout= is required and must match an NX thread "
                    + "table entry exactly (zh NX12 format M30_X_1.0, underscore "
                    + "separators) - NX reads dia/pitch/angle from the table when "
                    + "a callout is set; 'Invalid thread table entry.' means the "
                    + "string missed the table");
            if (lf == -1) lf = (lenStr.Length > 0) ? 0 : 1;   // length -> FIXED_LENGTH, else FULL_THREAD

            Face cylFace = faces[cylIdx];
            Face startFace = faces[stIdx];

            NXOpen.UF.UFSession uf = NXOpen.UF.UFSession.GetUFSession();
            int cylTag = (int)(object)cylFace.Tag;
            int startTag = (int)(object)startFace.Tag;

            // Host-face gate (live 2026-11-19): only a type-16 analytic
            // cylinder carries a thread; type-20 extruded walls get
            // "No target solid defined." even with perfect parameters.
            int ftype = 0;
            double[] fPoint = new double[3];
            double[] fDir = new double[3];
            double[] fBox = new double[6];
            double fRad = 0.0, fRadData = 0.0;
            int fNorm = 0;
            uf.Modl.AskFaceData((Tag)(object)cylTag, out ftype, fPoint, fDir, fBox, out fRad, out fRadData, out fNorm);
            if (ftype != 16)
                return ErrJson("cyl_face " + cylIdx + " is UF type " + ftype
                    + " - symbolic threads need a type-16 ANALYTIC cylinder "
                    + "(nx_create_stock cyl / nx_revolve / boss hosts); a "
                    + "type-20 extruded side wall is rejected by NX "
                    + "(live: 'No target solid defined.')");

            // Start face must be planar (the sample's s_face is type 22) and
            // its outward normal defines the axis running INTO the cylinder.
            double[] sPoint = new double[3];
            double[] sDir = new double[3];
            double[] sBox = new double[6];
            double sRad = 0.0, sRadData = 0.0;
            int sType = 0, sNorm = 0;
            uf.Modl.AskFaceData((Tag)(object)startTag, out sType, sPoint, sDir, sBox, out sRad, out sRadData, out sNorm);
            if (sType != 22)
                return ErrJson("start_face " + stIdx + " is UF type " + sType
                    + " - the thread start must be a type-22 planar end cap "
                    + "adjacent to the cylinder");
            double[] axis = new double[] { -sDir[0], -sDir[1], -sDir[2] };

            int beforeCount = _part.Features.ToArray().Length;
            int newTag;
            int rc = SymbThreadCreateRaw(
                cylTag, startTag, axis,
                0,           // include_instances = NO_INSTANCES (GUI value)
                hand,        // 1 = RIGHT_HAND, 2 = LEFT_HAND
                lf,          // 0 = FIXED_LENGTH (with length), 1 = FULL_THREAD
                0,           // tapered = NON_TAPERED
                numStarts,
                lenStr,
                form,
                method,
                callout,
                "", "", "", "", "",   // dia/pitch/angle: table supplies them
                internalFlag,
                out newTag);
            if (rc != 0)
            {
                string cause = SymbThreadFailMsg(rc);
                string hint = "";
                if (cause.IndexOf("thread table", StringComparison.OrdinalIgnoreCase) >= 0)
                    hint = " - the callout must match an NX thread table entry "
                        + "exactly (zh NX12: M30_X_1.0 underscore format; pick a "
                        + "callout the NX thread dialog offers for that diameter)";
                else if (cause.IndexOf("overlap", StringComparison.OrdinalIgnoreCase) >= 0)
                    hint = " - this cylindrical face already carries a symbolic "
                        + "thread (one per face); delete it first "
                        + "(nx_delete_feature)";
                else if (cause.IndexOf("target solid", StringComparison.OrdinalIgnoreCase) >= 0)
                    hint = " - the cylinder face is not an analytic type-16 face";
                return ErrJson("create_symb_thread failed ret=0x" + rc.ToString("x")
                    + ": " + cause + hint + " (cyl_face " + cylIdx + ", start_face "
                    + stIdx + ", callout " + callout + ")");
            }

            // Verification: native ask roundtrip must read back the same
            // faces, and the feature count must have grown.
            IntPtr askBuf = Marshal.AllocHGlobal(0x88);
            Marshal.Copy(new byte[0x88], 0, askBuf, 0x88);
            int rrc = UFAskSymbThreadRaw(newTag, askBuf);
            if (rrc != 0)
            {
                Marshal.FreeHGlobal(askBuf);
                return ErrJson("symb thread created (tag " + newTag + ") but ask "
                    + "read-back failed ret=0x" + rrc.ToString("x"));
            }
            int rbCyl = Marshal.ReadInt32(askBuf, 0x00);
            int rbStart = Marshal.ReadInt32(askBuf, 0x04);
            int rbLf = Marshal.ReadInt32(askBuf, 0x28);
            IntPtr rbCalloutPtr = Marshal.ReadIntPtr(askBuf, 0x50);
            string rbCallout = (rbCalloutPtr == IntPtr.Zero) ? ""
                : Marshal.PtrToStringAnsi(rbCalloutPtr);
            UFFreeSymbThreadDataRaw(askBuf);
            Marshal.FreeHGlobal(askBuf);
            if (rbCyl != cylTag || rbStart != startTag)
                return ErrJson("symb thread round-trip mismatch: cyl_face "
                    + rbCyl + " != " + cylTag + " or start_face " + rbStart
                    + " != " + startTag);
            int afterCount = _part.Features.ToArray().Length;
            if (afterCount <= beforeCount)
                return ErrJson("symb thread created but feature count did not "
                    + "grow (" + beforeCount + " -> " + afterCount + ")");

            // Feature name for the response (nice-to-have read-back)
            string fname = "";
            foreach (Feature f in _part.Features.ToArray())
            {
                if ((int)(object)f.Tag == newTag)
                {
                    fname = SafeFeatName(f);
                    break;
                }
            }
            string msg = "symbolic thread created on face " + cylIdx
                + " (callout=" + callout + ", form=" + form
                + ", lf=" + (lf == 0 ? "fixed" + (lenStr.Length > 0 ? " len=" + lenStr : "") : "full")
                + ", hand=" + (hand == 1 ? "rh" : "lh")
                + ", internal=" + internalFlag
                + "); ask roundtrip callout=" + rbCallout + " lf=" + rbLf;
            return "{\"ok\":true,\"thread_tag\":" + newTag
                + ",\"feature_name\":\"" + Esc(fname) + "\""
                + ",\"cyl_face\":" + cylTag
                + ",\"start_face\":" + startTag
                + ",\"callout\":\"" + Esc(callout) + "\""
                + ",\"form\":\"" + Esc(form) + "\""
                + ",\"length_flag\":" + lf
                + ",\"axis\":[" + V3(axis[0]) + "," + V3(axis[1]) + "," + V3(axis[2]) + "]"
                + ",\"result\":\"" + Esc(msg) + "\"}";
        }
        catch (Exception e)
        {
            return ErrJson("create_symb_thread failed: " + e.Message);
        }
    }

    // nx_probe_sxline <section_view_id>  (诊断探针，未暴露 MCP)
    // Dumps a section view's section-line internals: type + revolved/simple
    // readback (angles, rotation-point object, legs) + per-segment assoc
    // objects - used to pin down where NX actually stored builder leg points.
    private static string ProbeSxline(string[] parts)
    {
        if (parts.Length < 2)
            return ErrJson("usage: nx_probe_sxline <section_view_id>");
        try
        {
            _session = Session.GetSession();
            if (_part == null) return ErrJson("no active part");
            DrawingSheet sheet;
            DraftingView view = ResolveViewAnySheet(parts[1].Trim(), out sheet);
            NXOpen.UF.UFSession uf = NXOpen.UF.UFSession.GetUFSession();
            Tag sxline;
            uf.Draw.AskSxlineOfSxview(view.Tag, out sxline);
            if (sxline == Tag.Null) return ErrJson("no section line for this view");
            NXOpen.UF.UFDraw.SxlineType stype;
            uf.Draw.AskSxlineType(sxline, out stype);
            var sb = new StringBuilder();
            sb.Append("{\"ok\":true,\"sxline_type\":\"").Append(stype.ToString()).Append("\"");
            try
            {
                double[] stepDir = new double[3];   // .NET wrapper wants length-3 buffers
                double[] arrowDir = new double[3];
                Tag pview;
                NXOpen.UF.UFDrf.Object rotpt;
                int numSxviews;
                Tag[] sxviewTags;
                int numSxsegs, numLeg1;
                NXOpen.UF.UFDraw.SxlineLeg cutLeg;
                Tag[] sxsegTags;
                NXOpen.UF.UFDraw.SxlineStatus status;
                uf.Draw.AskRevolvedSxline(sxline, stepDir, arrowDir, out pview, out rotpt,
                    out numSxviews, out sxviewTags, out numSxsegs, out numLeg1,
                    out cutLeg, out sxsegTags, out status);
                sb.Append(",\"step_dir\":[").Append(V3(stepDir[0])).Append(",")
                  .Append(V3(stepDir[1])).Append("]");
                sb.Append(",\"arrow_dir\":[").Append(V3(arrowDir[0])).Append(",")
                  .Append(V3(arrowDir[1])).Append("]");
                sb.Append(",\"rotpt_assoc\":\"").Append(rotpt.object_assoc_type.ToString()).Append("\"");
                sb.Append(",\"rotpt_dwg_pos\":[");
                if (rotpt.assoc_dwg_pos != null && rotpt.assoc_dwg_pos.Length >= 2)
                    sb.Append(V3(rotpt.assoc_dwg_pos[0])).Append(",").Append(V3(rotpt.assoc_dwg_pos[1]));
                sb.Append("]");
                sb.Append(",\"num_sxviews\":").Append(numSxviews);
                sb.Append(",\"num_sxsegs\":").Append(numSxsegs);
                sb.Append(",\"num_leg1_sxsegs\":").Append(numLeg1);
                sb.Append(",\"cut_plane_leg\":\"").Append(cutLeg.ToString()).Append("\"");
                sb.Append(",\"status\":\"").Append(status.ToString()).Append("\"");
                // per-segment detail (AskSxlineSxseg wants a SEGMENT tag)
                sb.Append(",\"segs\":[");
                if (sxsegTags != null)
                {
                    for (int i = 0; i < sxsegTags.Length; i++)
                    {
                        if (i > 0) sb.Append(",");
                        sb.Append("{\"tag\":").Append(sxsegTags[i]);
                        try
                        {
                            NXOpen.UF.UFDraw.SxsegInfo info;
                            Tag curveTag;
                            NXOpen.UF.UFDrf.Object[] objs;
                            uf.Draw.AskSxlineSxseg(sxsegTags[i], out info, out curveTag, out objs);
                            sb.Append(",\"seg_type\":\"").Append(info.sxseg_type.ToString())
                              .Append("\",\"leg\":\"").Append(info.leg_num.ToString())
                              .Append("\",\"angle\":").Append(V3(info.sxseg_angle));
                            if (objs != null && objs.Length > 0 && objs[0].assoc_dwg_pos != null
                                && objs[0].assoc_dwg_pos.Length >= 2)
                                sb.Append(",\"dwg_pos\":[").Append(V3(objs[0].assoc_dwg_pos[0]))
                                  .Append(",").Append(V3(objs[0].assoc_dwg_pos[1])).Append("]");
                        }
                        catch (Exception ex2)
                        {
                            sb.Append(",\"err\":\"").Append(Esc(ex2.Message.Replace('\n', ' ')
                                .Replace('\r', ' '))).Append("\"");
                        }
                        sb.Append("}");
                    }
                }
                sb.Append("]");
            }
            catch (Exception er)
            {
                sb.Append(",\"revolved_readback\":\"")
                  .Append(Esc(er.Message.Replace('\n', ' ').Replace('\r', ' ')))
                  .Append("\"");
            }
            sb.Append("}");
            return sb.ToString();
        }
        catch (Exception e)
        {
            return ErrJson("probe_sxline failed: " + e.Message);
        }
    }

    // nx_probe_symb_thread <body_id> <cyl_idx> <start_idx> [cyl2_idx] [start2_idx]
    // Experimental matrix probe for UF_MODL.CreateSymbThread (NOT exposed to
    // MCP): runs ~10 variants (length_flag 1..4, rotation 0/1, full/empty dia
    // fields, CreateSymbThread vs CreateSymbThread2(false/true), flipped axis,
    // internal on the second face pair) and reports each variant's raw error.
    // Based on the project's "direction-combination probing" method.
    private static string ProbeSymbThread(string[] parts)
    {
        if (parts.Length < 4)
            return ErrJson("usage: nx_probe_symb_thread <body_id> <cyl_idx> <start_idx> [cyl2_idx] [start2_idx]");
        try
        {
            _session = Session.GetSession();
            if (_part == null) return ErrJson("no active part");
            try { _session.ApplicationSwitchImmediate("UG_APP_MODELING"); }
            catch (Exception ea) { Log("app switch warn: " + ea.Message); }
            Body body = GetBody(parts[1]);
            Face[] faces = body.GetFaces();
            int cylIdx = int.Parse(parts[2], CultureInfo.InvariantCulture);
            int stIdx = int.Parse(parts[3], CultureInfo.InvariantCulture);
            int cyl2 = (parts.Length > 4) ? int.Parse(parts[4], CultureInfo.InvariantCulture) : cylIdx;
            int st2 = (parts.Length > 5) ? int.Parse(parts[5], CultureInfo.InvariantCulture) : stIdx;
            Tag cylTag = faces[cylIdx].Tag;
            Tag startTag = faces[stIdx].Tag;
            Tag cyl2Tag = faces[cyl2].Tag;
            Tag st2Tag = faces[st2].Tag;

            NXOpen.UF.UFSession uf = NXOpen.UF.UFSession.GetUFSession();
            double[] sDir = new double[3];
            double[] sPt = new double[3];
            double[] sBox = new double[6];
            double sRad = 0.0, sRadData = 0.0;
            int sType = 0, sNorm = 0;
            uf.Modl.AskFaceData(startTag, out sType, sPt, sDir, sBox, out sRad, out sRadData, out sNorm);
            double[] axisIn = new double[3] { -sDir[0], -sDir[1], -sDir[2] };
            double[] axisFlip = new double[3] { sDir[0], sDir[1], sDir[2] };

            var results = new List<string>();
            string[] names = new string[] {
                "lf2_rot0_v1_emptydia", "lf2_rot0_v1_fulldia", "lf4_len30_v1_fulldia",
                "lf1_v1_fulldia", "lf3_v1_fulldia", "rot1_lf2_v1_fulldia",
                "v2false_lf2_fulldia", "v2true_lf2_fulldia",
                "axisflip_lf2_v1_fulldia", "internal_lf2_v1_fulldia"
            };
            for (int v = 0; v < 10; v++)
            {
                NXOpen.UF.UFModl.SymbThreadData td = new NXOpen.UF.UFModl.SymbThreadData();
                td.include_instances = 1;
                td.tapered = 0;
                td.num_starts = 1;
                td.form = "Uniform";
                td.method = "Cut";
                td.pitch = "1.5";
                td.angle = "60";
                td.callout = "M60x1.5";
                td.major_dia = "60";
                td.minor_dia = "58.16";
                td.tapped_dia = "58.7";
                switch (v)
                {
                    case 0:
                        td.cyl_face = cylTag; td.start_face = startTag;
                        td.axis_direction = axisIn; td.rotation = 0; td.length_flag = 2;
                        td.major_dia = ""; td.minor_dia = ""; td.tapped_dia = "";
                        break;
                    case 1:
                        td.cyl_face = cylTag; td.start_face = startTag;
                        td.axis_direction = axisIn; td.rotation = 0; td.length_flag = 2;
                        break;
                    case 2:
                        td.cyl_face = cylTag; td.start_face = startTag;
                        td.axis_direction = axisIn; td.rotation = 0; td.length_flag = 4;
                        td.length = "30";
                        break;
                    case 3:
                        td.cyl_face = cylTag; td.start_face = startTag;
                        td.axis_direction = axisIn; td.rotation = 0; td.length_flag = 1;
                        break;
                    case 4:
                        td.cyl_face = cylTag; td.start_face = startTag;
                        td.axis_direction = axisIn; td.rotation = 0; td.length_flag = 3;
                        break;
                    case 5:
                        td.cyl_face = cylTag; td.start_face = startTag;
                        td.axis_direction = axisIn; td.rotation = 1; td.length_flag = 2;
                        break;
                    case 6:
                    case 7:
                        td.cyl_face = cylTag; td.start_face = startTag;
                        td.axis_direction = axisIn; td.rotation = 0; td.length_flag = 2;
                        break;
                    case 8:
                        td.cyl_face = cylTag; td.start_face = startTag;
                        td.axis_direction = axisFlip; td.rotation = 0; td.length_flag = 2;
                        break;
                    case 9:
                        td.cyl_face = cyl2Tag; td.start_face = st2Tag;
                        td.axis_direction = axisIn; td.rotation = 0; td.length_flag = 2;
                        td.internal_thread = true;
                        td.major_dia = "10"; td.minor_dia = "8.16"; td.tapped_dia = "8.7";
                        td.pitch = "1.25"; td.callout = "M10x1.25";
                        break;
                }
                string err = "";
                Tag threadTag = Tag.Null;
                try
                {
                    if (v == 6 || v == 7)
                    {
                        bool flip = (v == 7);
                        uf.Modl.CreateSymbThread2(ref td, flip, out threadTag);
                    }
                    else
                    {
                        uf.Modl.CreateSymbThread(ref td, out threadTag);
                    }
                }
                catch (Exception e) { err = e.Message; }
                if (threadTag != Tag.Null && err.Length == 0)
                    results.Add(names[v] + " -> OK tag=" + threadTag);
                else
                    results.Add(names[v] + " -> FAIL: " + err + " tag=" + threadTag);
            }
            var sb = new StringBuilder();
            sb.Append("{\"ok\":true,\"probe\":[");
            for (int i = 0; i < results.Count; i++)
            {
                if (i > 0) sb.Append(",");
                sb.Append("\"").Append(Esc(results[i])).Append("\"");
            }
            sb.Append("],\"result\":\"probe done\"}");
            return sb.ToString();
        }
        catch (Exception e)
        {
            return ErrJson("probe_symb_thread failed: " + e.Message);
        }
    }

    // ---- F1 ask-back route (2026-11-18 shift 41b) ---------------------------
    // F1 trace verdict: the GUI symbolic thread does NOT go through the
    // libufun.dll UF_MODL_*symb_thread* exports (hooks live for the whole
    // GUI operation, zero events - the legacy dialog drives internal C++).
    // So instead of diffing the GUI's create call we ASK the GUI-created
    // thread feature for its parameters - NX's own ground truth - and
    // optionally replay a create with exactly those values on the same
    // faces. Ask is <OF> (NX fills the struct), a direction the proven-
    // correct marshal never exercises; to stay wrapper-independent we
    // P/Invoke the native exports with our own layout from
    // uf_modl_types.h:2286 (cyl@0 start@4 axis@8(24B) 5 int @0x20..0x34,
    // 9 char* @0x38..0x78, logical internal @0x80, buffer 0x88) and read
    // the ANSI strings out of the char* slots ourselves. NX-allocated
    // strings are freed via UF_MODL_free_symb_thread_data before the
    // buffer is released. Replay strings are OUR allocations (freed here,
    // never via free_symb_thread_data).
    [DllImport("libufun.dll", EntryPoint = "UF_MODL_ask_symb_thread_parms")]
    private static extern int UFAskSymbThreadRaw(int thread_obj_id, IntPtr parameters);

    [DllImport("libufun.dll", EntryPoint = "UF_MODL_free_symb_thread_data")]
    private static extern void UFFreeSymbThreadDataRaw(IntPtr thread);

    [DllImport("libufun.dll", EntryPoint = "UF_MODL_create_symb_thread")]
    private static extern int UFCreateSymbThreadRaw(IntPtr parameters, out int thread_obj_id);

    // UF_get_fail_message(uf.h:405): message is a CALLER 133-byte buffer
    // (not NX-allocated) - the instant ret-code translator for the probe
    // matrix; without it 0xa41b2 is just a number.
    [DllImport("libufun.dll", EntryPoint = "UF_get_fail_message")]
    private static extern int UFGetFailMessageRaw(int failCode, byte[] message133);

    private static string SymbThreadFailMsg(int rc)
    {
        if (rc == 0) return "";
        try
        {
            var b = new byte[133];
            int r = UFGetFailMessageRaw(rc, b);
            if (r != 0) return "(fail_message ret=0x" + r.ToString("x") + ")";
            int n = Array.IndexOf(b, (byte)0);
            if (n < 0) n = b.Length;
            return System.Text.Encoding.ASCII.GetString(b, 0, n).TrimEnd();
        }
        catch (Exception e)
        {
            return "(fail_msg exception: " + e.Message + ")";
        }
    }

    private static readonly string[] _SYMB_THREAD_SLOTS = new string[] {
        "length", "form", "method", "callout", "major_dia",
        "minor_dia", "tapped_dia", "pitch", "angle" };

    private static string ProbeSymbAsk(string[] parts)
    {
        if (_part == null) return ErrJson("no active part");
        if (parts.Length < 2)
            return ErrJson("usage: nx_probe_symb_ask <feature_spec> [replay=1]");
        if (_session == null) _session = Session.GetSession();
        Feature tf = ResolveFeatureSpec(parts[1]);
        if (tf == null)
            return ErrJson("thread feature not found: " + parts[1]
                + " (see nx_list_features)");
        bool replay = (parts.Length > 2 && parts[2].Trim() == "replay=1");

        IntPtr askBuf = Marshal.AllocHGlobal(0x88);
        Marshal.Copy(new byte[0x88], 0, askBuf, 0x88);
        int rc = UFAskSymbThreadRaw((int)(object)tf.Tag, askBuf);
        if (rc != 0)
        {
            Marshal.FreeHGlobal(askBuf);
            return ErrJson("ask_symb_thread_parms failed ret=0x" +
                rc.ToString("x") + " on feature '" + parts[1] + "'");
        }
        var sb = new StringBuilder();
        sb.Append("{\"ok\":true,\"feature_name\":\"").Append(Esc(SafeFeatName(tf)))
          .Append("\",\"tag\":").Append((int)(object)tf.Tag)
          .Append(",\"cyl_face\":").Append(Marshal.ReadInt32(askBuf, 0x00))
          .Append(",\"start_face\":").Append(Marshal.ReadInt32(askBuf, 0x04));
        double[] axis = new double[3];
        Marshal.Copy(askBuf + 8, axis, 0, 3);
        sb.Append(",\"axis\":[").Append(V3(axis[0])).Append(',')
          .Append(V3(axis[1])).Append(',').Append(V3(axis[2])).Append(']');
        for (int i = 0; i < 5; i++)
            sb.Append(",\"").Append(new string[] { "include_instances",
                "rotation", "length_flag", "tapered", "num_starts" }[i])
              .Append("\":").Append(Marshal.ReadInt32(askBuf, 0x20 + i * 4));
        var slotVals = new string[9];
        for (int i = 0; i < 9; i++)
        {
            IntPtr p = Marshal.ReadIntPtr(askBuf, 0x38 + i * 8);
            slotVals[i] = (p == IntPtr.Zero) ? "" : Marshal.PtrToStringAnsi(p);
            sb.Append(",\"").Append(_SYMB_THREAD_SLOTS[i]).Append("\":\"")
              .Append(Esc(slotVals[i])).Append('"');
        }
        sb.Append(",\"internal\":").Append(Marshal.ReadInt32(askBuf, 0x80));

        if (!replay)
        {
            UFFreeSymbThreadDataRaw(askBuf);
            Marshal.FreeHGlobal(askBuf);
            sb.Append('}');
            return sb.ToString();
        }

        // replay=1: create with EXACTLY the asked values on the SAME faces.
        // The asked data is what NX stored for the GUI thread, so a replay
        // failure would mean the wall is pre-state (dialog-only), not data.
        IntPtr repBuf = Marshal.AllocHGlobal(0x88);
        Marshal.Copy(new byte[0x88], 0, repBuf, 0x88);
        var repStrs = new IntPtr[9];
        int beforeCount = _part.Features.ToArray().Length;
        int rc2 = -1;
        int newTag = 0;
        try
        {
            Marshal.WriteInt32(repBuf, 0x00, Marshal.ReadInt32(askBuf, 0x00));
            Marshal.WriteInt32(repBuf, 0x04, Marshal.ReadInt32(askBuf, 0x04));
            Marshal.Copy(askBuf + 8, axis, 0, 3);
            Marshal.Copy(axis, 0, repBuf + 8, 3);
            for (int i = 0; i < 5; i++)
                Marshal.WriteInt32(repBuf, 0x20 + i * 4,
                    Marshal.ReadInt32(askBuf, 0x20 + i * 4));
            for (int i = 0; i < 9; i++)
            {
                repStrs[i] = Marshal.StringToHGlobalAnsi(slotVals[i]);
                Marshal.WriteIntPtr(repBuf, 0x38 + i * 8, repStrs[i]);
            }
            Marshal.WriteInt32(repBuf, 0x80, Marshal.ReadInt32(askBuf, 0x80));
            rc2 = UFCreateSymbThreadRaw(repBuf, out newTag);
        }
        finally
        {
            foreach (IntPtr p in repStrs)
                if (p != IntPtr.Zero) Marshal.FreeHGlobal(p);
            Marshal.FreeHGlobal(repBuf);
        }
        UFFreeSymbThreadDataRaw(askBuf);
        Marshal.FreeHGlobal(askBuf);

        int afterCount = _part.Features.ToArray().Length;
        sb.Append(",\"replay\":{\"ret\":").Append(rc2)
          .Append(",\"ret_hex\":\"0x").Append(rc2.ToString("x")).Append('"')
          .Append(",\"err\":\"").Append(Esc(SymbThreadFailMsg(rc2))).Append('"')
          .Append(",\"new_tag\":").Append(newTag)
          .Append(",\"features_before\":").Append(beforeCount)
          .Append(",\"features_after\":").Append(afterCount)
          .Append(",\"created\":").Append(afterCount > beforeCount
              || newTag != 0 ? "true" : "false")
          .Append('}');
        sb.Append('}');
        return sb.ToString();
    }

    private static string SafeFeatName(Feature f)
    {
        try { return f.GetFeatureName() ?? ""; } catch { return ""; }
    }

    // Raw native create with our own 0x88 layout (see ProbeSymbAsk) - the
    // variant matrix driver. Strings are OUR allocations, freed here (never
    // via UF_MODL_free_symb_thread_data, which belongs to ask-allocated
    // buffers).
    private static int SymbThreadCreateRaw(int cylFace, int startFace, double[] axis,
        int incl, int rot, int lf, int tapered, int nstarts,
        string length, string form, string method, string callout,
        string major, string minor, string tapped, string pitch, string angle,
        int internalFlag, out int newTag)
    {
        newTag = 0;
        IntPtr buf = Marshal.AllocHGlobal(0x88);
        Marshal.Copy(new byte[0x88], 0, buf, 0x88);
        var strs = new IntPtr[9];
        int rc;
        try
        {
            Marshal.WriteInt32(buf, 0x00, cylFace);
            Marshal.WriteInt32(buf, 0x04, startFace);
            Marshal.Copy(axis, 0, buf + 8, 3);
            Marshal.WriteInt32(buf, 0x20, incl);
            Marshal.WriteInt32(buf, 0x24, rot);
            Marshal.WriteInt32(buf, 0x28, lf);
            Marshal.WriteInt32(buf, 0x2C, tapered);
            Marshal.WriteInt32(buf, 0x30, nstarts);
            string[] vals = new string[] { length, form, method, callout,
                major, minor, tapped, pitch, angle };
            for (int i = 0; i < 9; i++)
            {
                strs[i] = Marshal.StringToHGlobalAnsi(vals[i] ?? "");
                Marshal.WriteIntPtr(buf, 0x38 + i * 8, strs[i]);
            }
            Marshal.WriteInt32(buf, 0x80, internalFlag);
            rc = UFCreateSymbThreadRaw(buf, out newTag);
        }
        finally
        {
            foreach (IntPtr p in strs)
                if (p != IntPtr.Zero) Marshal.FreeHGlobal(p);
            Marshal.FreeHGlobal(buf);
        }
        return rc;
    }

    // nx_probe_symb_createm <body_id> <cyl_idx> <start_idx>  (2026-11-18
    // shift 41b, retained unexposed) — controlled variant matrix from the
    // F1 ask-back ground truth (GUI thread on _model2: callout=M30_X_1.0
    // NX-table format, form=GB193, method=Cut, rotation=1 RIGHT_HAND,
    // length_flag=0 FIXED_LENGTH + length expression, NON_TAPERED,
    // num_starts=1, include_instances=0). Header doc: with a callout the
    // dia/pitch values are READ FROM THE THREAD TABLE (structure values
    // ignored except length) - so the callout must match the table
    // exactly, which the old ten-variant probe ("M60x1.5") never did.
    // Constants decoded from uf_modl_types.h:144-151: FIXED_LENGTH=0,
    // FULL_THREAD=1, RIGHT_HAND=1, LEFT_HAND=2, TAPERED=1, NON_TAPERED=0
    // (the old probe never tried length_flag=0).
    private static string ProbeSymbCreateM(string[] parts)
    {
        if (_part == null) return ErrJson("no active part");
        if (parts.Length < 4)
            return ErrJson("usage: nx_probe_symb_createm <body_id> <cyl_idx> <start_idx>");
        try
        {
            _session = Session.GetSession();
            if (_part == null) return ErrJson("no active part");
            try { _session.ApplicationSwitchImmediate("UG_APP_MODELING"); }
            catch (Exception ea) { Log("app switch warn: " + ea.Message); }
            Body body = GetBody(parts[1]);
            Face[] faces = body.GetFaces();
            int cylIdx = int.Parse(parts[2], CultureInfo.InvariantCulture);
            int stIdx = int.Parse(parts[3], CultureInfo.InvariantCulture);
            int cylTag = (int)(object)faces[cylIdx].Tag;
            int stTag = (int)(object)faces[stIdx].Tag;

            double[] sDir = new double[3];
            double[] sPt = new double[3];
            double[] sBox = new double[6];
            double sRad = 0.0, sRadData = 0.0;
            int sType = 0, sNorm = 0;
            NXOpen.UF.UFSession.GetUFSession().Modl.AskFaceData(
                (Tag)(object)stTag, out sType, sPt, sDir, sBox, out sRad, out sRadData, out sNorm);
            double[] axis = new double[] { -sDir[0], -sDir[1], -sDir[2] };

            // name, callout, form, lf, length
            var variants = new List<object[]> {
                new object[] { "table_fixed_lf0", "M30_X_1.0", "GB193", 0, "10" },
                new object[] { "table_full_lf1", "M30_X_1.0", "GB193", 1, "" },
                new object[] { "table_fixed_withvals", "M30_X_1.0", "GB193", 0, "10" },
                new object[] { "manual_nocallout", "", "GB193", 0, "10" },
                new object[] { "table_xformat", "M30x1.0", "GB193", 0, "10" },
                new object[] { "table_form_metric", "M30_X_1.0", "Metric", 0, "10" },
            };
            var results = new List<string>();
            int beforeCount = _part.Features.ToArray().Length;
            for (int v = 0; v < variants.Count; v++)
            {
                var va = variants[v];
                bool withVals = ((string)va[0]) == "table_fixed_withvals";
                bool manual = ((string)va[0]) == "manual_nocallout";
                int newTag;
                int rc = SymbThreadCreateRaw(
                    cylTag, stTag, axis,
                    0,               // include_instances = NO_INSTANCES (GUI value)
                    1,               // rotation = RIGHT_HAND (GUI value)
                    (int)va[3],      // length_flag
                    0,               // tapered = NON_TAPERED (GUI value)
                    1,               // num_starts (GUI value)
                    (string)va[4],   // length
                    (string)va[2],   // form
                    "Cut",           // method (GUI value)
                    (string)va[1],   // callout
                    withVals || manual ? "30" : "",
                    withVals || manual ? "28.917" : "",
                    manual ? "" : (withVals ? "30" : ""),
                    manual || withVals ? "1.0" : "",
                    manual || withVals ? "60" : "",
                    0,               // internal = external (GUI value)
                    out newTag);
                int afterCount = _part.Features.ToArray().Length;
                results.Add("{\"v\":" + v + ",\"name\":\"" + va[0] +
                    "\",\"ret\":" + rc + ",\"ret_hex\":\"0x" + rc.ToString("x") +
                    "\",\"err\":\"" + Esc(SymbThreadFailMsg(rc)) +
                    "\",\"new_tag\":" + newTag +
                    ",\"features_after\":" + afterCount + "}");
                if (afterCount > beforeCount) beforeCount = afterCount;
            }
            var sb = new StringBuilder();
            sb.Append("{\"ok\":true,\"cyl_face\":").Append(cylTag)
              .Append(",\"start_face\":").Append(stTag)
              .Append(",\"axis\":[").Append(V3(axis[0])).Append(',')
              .Append(V3(axis[1])).Append(',').Append(V3(axis[2])).Append(']')
              .Append(",\"variants\":[").Append(string.Join(",", results))
              .Append("]}");
            return sb.ToString();
        }
        catch (Exception e)
        {
            return ErrJson("probe_symb_createm failed: " + e.Message);
        }
    }

    // nx_create_datum_symbol <letter> <x> <y>
    // Datum feature symbol (基准符号) - the GD&T datum-letter frame of process
    // drawings (GB/T 17851 / ISO 5459). Entry is
    // GdtDatumCollection.CreateDraftingDatumFeatureSymbolBuilder(null) - there
    // is no factory on AnnotationManager; found by reflection. Letter is the
    // datum letter (uppercased), position is sheet coordinates (mm).
    // Placement is standalone (no leader/attachment); the frame renders where
    // it is put, and NX verifies the datum count via GdtDatumCollection.
    private static string CreateDatumSymbol(string[] parts)
    {
        if (parts.Length < 4)
            return ErrJson("usage: nx_create_datum_symbol <letter> <x> <y> [lv=<view> lb=<body> le=<edge> [side=left|right]]");
        try
        {
            _session = Session.GetSession();
            if (_part == null) return ErrJson("no active part; run nx_create_part first");
            try { _session.ApplicationSwitchImmediate("UG_APP_DRAFTING"); }
            catch (Exception ea) { Log("app switch warn: " + ea.Message); }

            string letter = parts[1].Trim().ToUpperInvariant();
            if (letter.Length == 0 || letter.Length > 2)
                return ErrJson("datum letter must be 1-2 characters, got '" + letter + "'");
            double posx = D(parts[2]);
            double posy = D(parts[3]);

            // Optional leader: arrow lands on the referenced feature's edge.
            LeaderOpts lo = new LeaderOpts();
            ParseLeaderOpts(parts, 4, lo);

            // DraftingDatum : BaseDatum : Gdt, so the part-level Gdt collection
            // (_part.Gdts) is the counter that moves; Annotations.Datums did NOT
            // change (0 -> 0) even when the commit produced a real object.
            int before = 0;
            try { before = _part.Gdts.ToArray().Length; } catch { }

            NXOpen.Annotations.DraftingDatumFeatureSymbolBuilder db =
                _part.Annotations.Datums.CreateDraftingDatumFeatureSymbolBuilder(null);
            string jid = "";
            try
            {
                string lerr = AttachLeader(lo, db.Leader);
                if (lerr != null) return ErrJson(lerr);
                db.Letter = letter;
                db.Origin.OriginPoint = new Point3d(posx, posy, 0.0);
                NXOpen.Annotations.DraftingDatum sym =
                    (NXOpen.Annotations.DraftingDatum)db.Commit();
                if (sym != null)
                {
                    try { sym.SetName("MCP_DATUM_" + letter); } catch { }
                    try { jid = sym.JournalIdentifier; } catch { }
                }
            }
            finally { try { db.Destroy(); } catch { } }

            int after = 0;
            try { after = _part.Gdts.ToArray().Length; } catch { }
            if (string.IsNullOrEmpty(jid) && after <= before)
                return ErrJson("datum symbol created nothing (gdts "
                    + before + " -> " + after + ", committed object null or untracked)");
            try { _part.DrawingSheets.RefreshCurrentSheet(); } catch { }
            return OkJson("datum_symbol", jid,
                "datum '" + letter + "' created (gdts " + before + " -> " + after + ")");
        }
        catch (Exception e)
        {
            return ErrJson("create_datum_symbol failed: " + e.Message);
        }
    }

    // nx_create_gdt_frame <char> <tol> <x> <y> [d1=A] [d2=B] [d3=C] [shape=...] [mat=...]
    // Feature control frame (形位公差框) - the geometric-tolerance frame of
    // process drawings (GB/T 1182 / ISO 1101): characteristic symbol + tolerance
    // value + up to three datum letters. Route (reflection, 2026-11-05):
    // AnnotationManager.CreateDraftingFeatureControlFrameBuilder(null) plus a
    // CreateFeatureControlFrameDataBuilder(null) row appended into
    // FeatureControlFrameDataList; the counter that moves is
    // Annotations.Fcfs (FcfCollection.ToArray() -> Fcf[]). Characteristic
    // accepts English enum names here; Chinese GB/T names (平面度 etc.) are
    // mapped Python-side because this source is read by csc with the ANSI
    // codepage and non-ASCII string literals would garble (UTF-8 no BOM).
    // Standalone sheet-coordinate placement like the datum symbol; no leader.
    private static string CreateGdtFrame(string[] parts)
    {
        if (parts.Length < 5)
            return ErrJson("usage: nx_create_gdt_frame <char> <tol> <x> <y> "
                + "[d1=A] [d2=B] [d3=C] [shape=diameter|none|spherical|square] [mat=mmc|lmc|rfs]");
        try
        {
            _session = Session.GetSession();
            if (_part == null) return ErrJson("no active part; run nx_create_part first");
            try { _session.ApplicationSwitchImmediate("UG_APP_DRAFTING"); }
            catch (Exception ea) { Log("app switch warn: " + ea.Message); }

            string charTok = parts[1].Trim();
            string tol = parts[2].Trim();
            double posx = D(parts[3]);
            double posy = D(parts[4]);

            FcfChar ch;
            if (!TryMapFcfCharacteristic(charTok, out ch))
                return ErrJson("unknown geometric characteristic '" + charTok
                    + "' (english names e.g. flatness/position/circularrunout; "
                    + "chinese names are mapped on the python side)");

            string d1 = "", d2 = "", d3 = "";
            FcfZoneShape zone =
                FcfZoneShape.None;
            FcfMatMod mat =
                FcfMatMod.None;

            // Optional leader options (lv=/lb=/le=/side=) come first among the
            // key=value tokens, then the existing frame options.
            LeaderOpts lo = new LeaderOpts();
            int oi = ParseLeaderOpts(parts, 5, lo);
            for (int i = oi; i < parts.Length; i++)
            {
                string tok = parts[i];
                if (tok.StartsWith("d1=", StringComparison.OrdinalIgnoreCase))
                {
                    d1 = tok.Substring(3).Trim().ToUpperInvariant();
                }
                else if (tok.StartsWith("d2=", StringComparison.OrdinalIgnoreCase))
                {
                    d2 = tok.Substring(3).Trim().ToUpperInvariant();
                }
                else if (tok.StartsWith("d3=", StringComparison.OrdinalIgnoreCase))
                {
                    d3 = tok.Substring(3).Trim().ToUpperInvariant();
                }
                else if (tok.StartsWith("shape=", StringComparison.OrdinalIgnoreCase))
                {
                    string s = tok.Substring(6).Trim().ToLowerInvariant();
                    if (s == "diameter" || s == "dia") zone =
                        FcfZoneShape.Diameter;
                    else if (s == "spherical" || s == "sph") zone =
                        FcfZoneShape.SphericalDiameter;
                    else if (s == "square" || s == "sq") zone =
                        FcfZoneShape.Square;
                    else zone =
                        FcfZoneShape.None;
                }
                else if (tok.StartsWith("mat=", StringComparison.OrdinalIgnoreCase))
                {
                    string s = tok.Substring(4).Trim().ToLowerInvariant();
                    if (s == "mmc") mat =
                        FcfMatMod.MaximumMaterialCondition;
                    else if (s == "lmc") mat =
                        FcfMatMod.LeastMaterialCondition;
                    else if (s == "rfs") mat =
                        FcfMatMod.RegardlessOfFeatureSize;
                }
            }
            if (d1.Length > 1 || d2.Length > 1 || d3.Length > 1)
                return ErrJson("datum letters must be single characters, got '"
                    + d1 + "/" + d2 + "/" + d3 + "'");

            // FcfCollection is the counter for drafting FCFs; Gdts also moves
            // (DraftingFeatureControlFrame : Gdt) - report both on failure.
            int before = 0, gdtBefore = 0;
            try { before = _part.Annotations.Fcfs.ToArray().Length; } catch { }
            try { gdtBefore = _part.Gdts.ToArray().Length; } catch { }

            NXOpen.Annotations.DraftingFeatureControlFrameBuilder fb =
                _part.Annotations.CreateDraftingFeatureControlFrameBuilder(null);
            string jid = "";
            try
            {
                string lerr = AttachLeader(lo, fb.Leader);
                if (lerr != null) return ErrJson(lerr);
                fb.Characteristic = ch;
                // SingleFrame style renders ONLY the builder's initial first row;
                // an appended second row is silently ignored (default value then
                // shows as "0.0"). So configure the existing row 0 in place.
                NXOpen.Annotations.FeatureControlFrameDataBuilder[] rows0 =
                    fb.FeatureControlFrameDataList.GetContents();
                NXOpen.Annotations.FeatureControlFrameDataBuilder row =
                    (rows0.Length > 0)
                        ? rows0[0]
                        : _part.Annotations.CreateFeatureControlFrameDataBuilder(null);
                row.ToleranceValue = tol;
                if (zone != FcfZoneShape.None)
                    row.ZoneShape = zone;
                if (mat != FcfMatMod.None)
                    row.MaterialModifier = mat;
                SetDatumRef(row.PrimaryDatumReference, d1);
                SetDatumRef(row.SecondaryDatumReference, d2);
                SetDatumRef(row.TertiaryDatumReference, d3);
                if (rows0.Length == 0)
                    fb.FeatureControlFrameDataList.Append(row);

                fb.Origin.OriginPoint = new Point3d(posx, posy, 0.0);
                // Commit returns NXObject (the concrete DraftingFeatureControlFrame
                // type name is absent from the NX12 assembly); no cast needed -
                // JournalIdentifier/SetName live on the base class.
                NXObject obj = fb.Commit();
                if (obj != null)
                {
                    try { obj.SetName("MCP_GDT"); } catch { }
                    try { jid = obj.JournalIdentifier; } catch { }
                }
            }
            finally { try { fb.Destroy(); } catch { } }

            int after = 0, gdtAfter = 0;
            try { after = _part.Annotations.Fcfs.ToArray().Length; } catch { }
            try { gdtAfter = _part.Gdts.ToArray().Length; } catch { }
            if (string.IsNullOrEmpty(jid) && after <= before && gdtAfter <= gdtBefore)
                return ErrJson("gdt frame created nothing (fcfs "
                    + before + " -> " + after + ", gdts " + gdtBefore + " -> " + gdtAfter + ")");
            try { _part.DrawingSheets.RefreshCurrentSheet(); } catch { }
            string prefix = (zone == FcfZoneShape.Diameter ? "dia " : "")
                + (zone == FcfZoneShape.SphericalDiameter ? "S " : "")
                + (zone == FcfZoneShape.Square ? "sq " : "");
            string dstr = (d1.Length > 0 ? "|" + d1 : "")
                + (d2.Length > 0 ? "|" + d2 : "")
                + (d3.Length > 0 ? "|" + d3 : "");
            if (mat == FcfMatMod.MaximumMaterialCondition)
                dstr += " (M)";
            else if (mat == FcfMatMod.LeastMaterialCondition)
                dstr += " (L)";
            return OkJson("gdt_frame", jid,
                "gdt frame '" + charTok + "' tol " + prefix + tol + dstr
                + " created (gdts " + gdtBefore + " -> " + gdtAfter + ")");
        }
        catch (Exception e)
        {
            return ErrJson("create_gdt_frame failed: " + e.Message);
        }
    }

    // Sets a datum letter on an FCF row's reference sub-builder; the fresh-row
    // references can be null (NX12) - skip instead of throwing, the caller
    // reports which references were missing via the loader log.
    private static void SetDatumRef(NXOpen.Annotations.DatumReferenceBuilder rb, string letter)
    {
        if (letter == null || letter.Length == 0) return;
        if (rb == null) { Log("gdt datum ref null, letter '" + letter + "' skipped"); return; }
        rb.Letter = letter;
    }

    // Maps an English characteristic token to FcfCharacteristic. Full enum
    // names (case-insensitive) plus the short forms process engineers type.
    private static bool TryMapFcfCharacteristic(
        string token,
        out FcfChar ch)
    {
        string s = token.Trim().ToLowerInvariant();
        switch (s)
        {
            case "straightness": ch = FcfChar.Straightness; return true;
            case "flatness": case "flat": ch = FcfChar.Flatness; return true;
            case "circularity": case "circ": case "roundness":
                ch = FcfChar.Circularity; return true;
            case "cylindricity": case "cyl": ch = FcfChar.Cylindricity; return true;
            case "profileofaline": case "lineprofile": ch = FcfChar.ProfileOfALine; return true;
            case "profileofasurface": case "surfaceprofile": case "profile":
                ch = FcfChar.ProfileOfASurface; return true;
            case "angularity": case "ang": ch = FcfChar.Angularity; return true;
            case "perpendicularity": case "perp": ch = FcfChar.Perpendicularity; return true;
            case "parallelism": case "par": ch = FcfChar.Parallelism; return true;
            case "position": case "pos": ch = FcfChar.Position; return true;
            case "concentricity": ch = FcfChar.Concentricity; return true;
            case "symmetry": case "sym": ch = FcfChar.Symmetry; return true;
            case "circularrunout": case "runout": ch = FcfChar.CircularRunout; return true;
            case "totalrunout": ch = FcfChar.TotalRunout; return true;
            default: ch = FcfChar.Straightness; return false;
        }
    }

    // nx_create_hole_table <body_id> <x> <y> [edges=i,j,...]
    // Hole table (孔表) for drilling/process drawings: labels every selected
    // hole in the views and places a coordinate table at the sheet position.
    // Route (reflection, 2026-11-05): HoleTableCollection.CreateHoleTableBuilder
    // + SelectedObjects (hole edges) + Origin. Counter = Annotations.HoleTables.
    // Without edges= all circular edges are picked, deduped by rim position +
    // circumference (a through hole has coincident top/bottom edges); the
    // builder's own hole filter is the second line of defence.
    // [RETIRED 2026-11-12 shift 20] The model-edge route below is dead:
    // the 2026-11-05 matrix (受 EZUItem §8) proved NX rejects MODEL edges
    // as hole-table objects ("所选对象无效") and the hole identity NX
    // wants lives in the VIEW. Superseded by CreateHoleTable2 (member
    // curves). Kept for the probe history; not reachable from dispatch.
    private static string CreateHoleTable_Retired(string[] parts)
    {
        if (parts.Length < 4)
            return ErrJson("usage: nx_create_hole_table <body_id> <x> <y> [edges=i,j,...] [view=<view_id>]");
        try
        {
            _session = Session.GetSession();
            if (_part == null) return ErrJson("no active part; run nx_create_part first");
            try { _session.ApplicationSwitchImmediate("UG_APP_DRAFTING"); }
            catch (Exception ea) { Log("app switch warn: " + ea.Message); }

            Body body = ResolveBody(parts[1].Trim());
            double posx = D(parts[2]);
            double posy = D(parts[3]);
            int[] pick = null;
            string viewTok = "";
            for (int i = 4; i < parts.Length; i++)
            {
                if (parts[i].StartsWith("edges=", StringComparison.OrdinalIgnoreCase))
                    pick = ParseIndices(parts[i].Substring(6));
                else if (parts[i].StartsWith("view=", StringComparison.OrdinalIgnoreCase))
                    viewTok = parts[i].Substring(5).Trim();
            }
            // the hole table measures hole coordinates against the view origin,
            // so an associated drafting view is required (plain sheet origin
            // fails Commit with "孔表的坐标原点无效")
            DraftingView htView = null;
            DrawingSheet htSheet = null;
            if (viewTok.Length > 0)
            {
                try { htView = ResolveViewAnySheet(viewTok, out htSheet); }
                catch (Exception ev) { return ErrJson("view '" + viewTok + "' not found: " + ev.Message); }
            }

            Edge[] edges = body.GetEdges();
            List<NXObject> sel = new List<NXObject>();
            if (pick != null)
            {
                foreach (int ix in pick)
                {
                    if (ix < 0 || ix >= edges.Length)
                        return ErrJson("edge_index out of range: " + ix + " (have " + edges.Length + ")");
                    sel.Add(edges[ix]);
                }
            }
            else
            {
                var seen = new HashSet<string>();
                foreach (Edge e in edges)
                {
                    string ctype = "";
                    try { ctype = e.SolidEdgeType.ToString(); } catch { }
                    // nx_hole builds circles as equal-radii ellipses, so NX
                    // reports the hole rim edges as "Elliptical"
                    if (ctype != "Circular" && ctype != "Elliptical") continue;
                    Point3d s = new Point3d(), en = new Point3d();
                    try { e.GetVertices(out s, out en); } catch { }
                    double len = 0.0;
                    try { len = e.GetLength(); } catch { }
                    // rim x/y + circumference identify the hole (a through hole
                    // has coincident top/bottom rims; z is dropped so both
                    // collapse to one hole)
                    string key = Math.Round((s.X + en.X) / 2.0, 2) + ","
                        + Math.Round((s.Y + en.Y) / 2.0, 2) + ","
                        + Math.Round(len, 2);
                    if (!seen.Add(key)) continue;
                    sel.Add(e);
                }
            }
            if (sel.Count == 0)
                return ErrJson("no hole edges selected (pass edges= indices from nx_list_edges,"
                    + " usually SolidEdgeType=Circular)");

            int before = 0;
            try { before = _part.Annotations.HoleTables.ToArray().Length; } catch { }

            NXOpen.Annotations.HoleTableBuilder hb =
                _part.Annotations.HoleTables.CreateHoleTableBuilder(null);
            string jid = "";
            int added = 0;
            try
            {
                foreach (NXObject o in sel)
                {
                    try
                    {
                        if (htView != null)
                        {
                            // hole rims must carry the view association, else
                            // Commit reports "孔表的所选对象无效"
                            Edge se = o as Edge;
                            Point3d ss = new Point3d(), sen = new Point3d();
                            if (se != null) { try { se.GetVertices(out ss, out sen); } catch { } }
                            hb.SelectedObjects.Add(o, htView, new Point3d(
                                (ss.X + sen.X) / 2.0, (ss.Y + sen.Y) / 2.0, (ss.Z + sen.Z) / 2.0));
                        }
                        else
                        {
                            hb.SelectedObjects.Add(o);
                        }
                        added++;
                    }
                    catch (Exception eo) { Log("hole table select warn: " + eo.Message); }
                }
                if (htView != null)
                {
                    try
                    {
                        hb.Origin.AnnotationView.SetValue(htView, htView,
                            new Point3d(posx, posy, 0.0));
                    }
                    catch (Exception ev) { Log("hole table view warn: " + ev.Message); }
                    // the ordinate origin (measurement datum) must be a POINT
                    // object in the view - a bare edge assoc did not satisfy the
                    // origin check ("孔表的坐标原点无效")
                    try
                    {
                        foreach (Edge oe in edges)
                        {
                            string octype = "";
                            try { octype = oe.SolidEdgeType.ToString(); } catch { }
                            if (octype != "Linear") continue;
                            Point3d os = new Point3d(), oen = new Point3d();
                            oe.GetVertices(out os, out oen);
                            Point3d corner = new Point3d(os.X, os.Y, os.Z);
                            NXOpen.Point pt = null;
                            try { pt = _part.Points.CreatePoint(corner); } catch (Exception ep) { Log("point create warn: " + ep.Message); }
                            if (pt != null)
                            {
                                hb.OrdinateOrigin.SetValue(pt, htView, corner);
                            }
                            else
                            {
                                hb.OrdinateOrigin.SetValue(oe, htView, corner);
                            }
                            break;
                        }
                    }
                    catch (Exception ev) { Log("hole table ordinate origin warn: " + ev.Message); }
                }
                hb.Origin.OriginPoint = new Point3d(posx, posy, 0.0);
                NXObject obj = hb.Commit();
                if (obj != null)
                {
                    try { obj.SetName("MCP_HOLE_TABLE"); } catch { }
                    try { jid = obj.JournalIdentifier; } catch { }
                }
            }
            finally { try { hb.Destroy(); } catch { } }

            int after = 0;
            try { after = _part.Annotations.HoleTables.ToArray().Length; } catch { }
            if (string.IsNullOrEmpty(jid) && after <= before)
                return ErrJson("hole table created nothing (hole tables "
                    + before + " -> " + after + ", selected " + added + " edges)");
            try { _part.DrawingSheets.RefreshCurrentSheet(); } catch { }
            return OkJson("hole_table", jid,
                "hole table created at " + posx + "," + posy + " ("
                + added + " hole edges selected, hole tables " + before + " -> " + after
                + "); open a view to see the hole labels");
        }
        catch (Exception e)
        {
            return ErrJson("create_hole_table failed: " + e.Message);
        }
    }

    // nx_delete_view <view_id>
    // Deletes a drafting view from its sheet. NX 12 .NET has no
    // DraftingView.Delete(); the GTAC route is UF_OBJ_delete_object on the view
    // tag. For section views SetDeleteSectionLine(true) also removes the
    // section line. Deletion is verified by the view count dropping.
    private static string DeleteViewCmd(string[] parts)
    {
        if (parts.Length < 2)
            return ErrJson("usage: nx_delete_view <view_id>");
        try
        {
            _session = Session.GetSession();
            if (_part == null) return ErrJson("no active part; run nx_create_part first");

            string token = parts[1].Trim();
            DrawingSheet sheet;
            DraftingView v = ResolveViewAnySheet(token, out sheet);
            string nm = "", ji = "";
            try { nm = v.Name; } catch { }
            try { ji = v.JournalIdentifier; } catch { }
            try { sheet.Open(); } catch { }

            int before = 0;
            try { before = sheet.GetDraftingViews().Length; } catch { }

            try { v.SetDeleteSectionLine(true); }
            catch (Exception es) { Log("set delete-section-line warn: " + es.Message); }

            NXOpen.UF.UFSession uf = NXOpen.UF.UFSession.GetUFSession();
            uf.Obj.DeleteObject(v.Tag);

            // a zero return does not guarantee deletion - verify by count + id
            int after = before;
            bool stillThere = false;
            try
            {
                DraftingView[] views = sheet.GetDraftingViews();
                after = views.Length;
                foreach (DraftingView w in views)
                {
                    string wj = ""; try { wj = w.JournalIdentifier; } catch { }
                    if (ji.Length > 0 && wj == ji) { stillThere = true; break; }
                }
            }
            catch (Exception ev) { Log("verify delete warn: " + ev.Message); }
            if (stillThere || after >= before)
                return ErrJson("view '" + nm + "' was not deleted (views " + before
                    + " -> " + after + "); it may be a dependent base/section view");
            return OkJson("deleted", ji,
                "drafting view '" + nm + "' deleted (views " + before + " -> " + after + ")");
        }
        catch (Exception e)
        {
            return ErrJson("delete_view failed: " + e.Message);
        }
    }

    // nx_list_assembly
    // Flattens the component assembly tree of the active part - the data source
    // for BOM / 明细表 / process routing tables. One JSON row per component
    // INSTANCE: {level, name, display, part, children}; 'part' is the child
    // part file path when the component is loaded in session.
    // Each row also carries "qty" (total instances of the same prototype part
    // across the whole assembly) and "attrs" (the prototype part's user
    // attributes - material / drawing number for the BOM). qty comes from a
    // pre-pass (CountParts); attrs reads the prototype part only when loaded.
    private static void CountParts(NXOpen.Assemblies.Component comp,
        Dictionary<string, int> counts)
    {
        NXOpen.Assemblies.Component[] children = null;
        try { children = comp.GetChildren(); }
        catch { return; } // broken component tree - nothing to count here
        if (children == null) return;
        foreach (NXOpen.Assemblies.Component child in children)
        {
            string p = "";
            try
            {
                NXOpen.BasePart proto = child.Prototype as NXOpen.BasePart;
                if (proto != null) p = proto.FullPath;
            }
            catch { }
            if (p.Length > 0)
            {
                if (!counts.ContainsKey(p)) counts[p] = 0;
                counts[p] = counts[p] + 1;
            }
            CountParts(child, counts);
        }
    }

    private static string PartAttributesJson(NXOpen.BasePart proto)
    {
        // String-valued user attributes of the prototype part (material,
        // drawing number...). Non-string / empty values are skipped; the part
        // must be loaded in session or this returns "{}".
        var asb = new StringBuilder();
        asb.Append("{");
        try
        {
            NXOpen.NXObject.AttributeInformation[] infos = proto.GetUserAttributes();
            bool first = true;
            foreach (NXOpen.NXObject.AttributeInformation ai in infos)
            {
                if (ai.StringValue == null || ai.StringValue.Length == 0) continue;
                if (!first) asb.Append(",");
                first = false;
                asb.Append("\"").Append(Esc(ai.Title)).Append("\":\"")
                    .Append(Esc(ai.StringValue)).Append("\"");
            }
        }
        catch { }
        asb.Append("}");
        return asb.ToString();
    }

    private static void WalkComponent(NXOpen.Assemblies.Component comp, int level,
        List<string> rows, ref int total, Dictionary<string, int> qty)
    {
        NXOpen.Assemblies.Component[] children;
        try { children = comp.GetChildren(); }
        catch (Exception gc)
        {
            // broken component (e.g. dangling instance after a failed wave
            // link) - report it as a row instead of killing the whole listing
            Log("walk component warn: " + gc.Message);
            if (rows.Count < 5000)
            {
                var eb = new StringBuilder();
                eb.Append("{\"level\":").Append(level);
                eb.Append(",\"name\":\"<broken>\"");
                eb.Append(",\"display\":\"").Append(Esc(gc.Message)).Append("\"");
                eb.Append(",\"part\":\"\",\"children\":0,\"qty\":1,\"attrs\":{}}");
                rows.Add(eb.ToString());
            }
            return;
        }
        foreach (NXOpen.Assemblies.Component child in children)
        {
            total++;
            if (rows.Count < 5000)
            {
                string nm = "", disp = "", part = "";
                int kids = 0, n = 1;
                try { nm = child.Name; } catch { }
                try { disp = child.DisplayName; } catch { }
                try { kids = child.GetChildren().Length; } catch { }
                NXOpen.BasePart proto = null;
                try
                {
                    proto = child.Prototype as NXOpen.BasePart;
                    if (proto != null) part = proto.FullPath;
                }
                catch { }
                if (part.Length > 0 && qty.ContainsKey(part)) n = qty[part];
                var sb = new StringBuilder();
                sb.Append("{\"level\":").Append(level);
                sb.Append(",\"name\":\"").Append(Esc(nm)).Append("\"");
                sb.Append(",\"display\":\"").Append(Esc(disp)).Append("\"");
                sb.Append(",\"part\":\"").Append(Esc(part)).Append("\"");
                sb.Append(",\"children\":").Append(kids);
                sb.Append(",\"qty\":").Append(n);
                sb.Append(",\"attrs\":")
                  .Append(proto != null ? PartAttributesJson(proto) : "{}");
                sb.Append("}");
                rows.Add(sb.ToString());
            }
            WalkComponent(child, level + 1, rows, ref total, qty);
        }
    }

    // nx_add_component <child_prt> [name=..] [refset=..] [x=..] [y=..] [z=..] [layer=..]
    // Add an existing part file as a component of the current work part's
    // assembly (装配添加组件, building assembly-process models: 工序装配/合件).
    // Route (reflection-confirmed NX12 signature, 2026-11-05):
    //   ComponentAssembly.AddComponent(childPath, refsetName, instanceName,
    //                                  Point3d origin, Matrix3x3 orientation,
    //                                  int layer, out PartLoadStatus)
    // The child file must exist; paths must not contain spaces (tokenised pipe
    // protocol, same as nx_open_part/nx_create_wave_link). Options:
    //   name=   instance name (default: child file name without extension)
    //   refset= reference set (default MODEL)
    //   x=/y=/z= placement origin in mm (default 0 0 0)
    //   layer=  0 = original layers (default), -1 = work layer, >0 fixed layer
    // Verification is by child count before -> after (the project's counting
    // rule); load problems of the child part are reported, not silently dropped.
    private static string AddComponentCmd(string[] parts)
    {
        if (parts.Length < 2)
            return ErrJson("usage: nx_add_component <child_prt> [name=..] [refset=..] "
                + "[x=..] [y=..] [z=..] [layer=..]");
        try
        {
            _session = Session.GetSession();
            if (_part == null)
                return ErrJson("no active part; open the assembly root with nx_open_part first");
            string childPath = parts[1];
            if (!File.Exists(childPath))
                return ErrJson("component part file not found: " + childPath);
            string workPath = "";
            try { workPath = _part.FullPath; } catch { }
            if (!string.IsNullOrEmpty(workPath) &&
                string.Equals(NormPath(workPath), NormPath(childPath), StringComparison.OrdinalIgnoreCase))
                return ErrJson("cannot add the work part itself as a component of itself");

            string instName = "";
            string refset = "MODEL";
            double px = 0.0, py = 0.0, pz = 0.0;
            int layer = 0;
            for (int i = 2; i < parts.Length; i++)
            {
                string t = parts[i];
                if (t.StartsWith("name=", StringComparison.OrdinalIgnoreCase))
                    instName = t.Substring(5).Trim();
                else if (t.StartsWith("refset=", StringComparison.OrdinalIgnoreCase))
                    refset = t.Substring(7).Trim();
                else if (t.StartsWith("x=", StringComparison.OrdinalIgnoreCase))
                    px = D(t.Substring(2));
                else if (t.StartsWith("y=", StringComparison.OrdinalIgnoreCase))
                    py = D(t.Substring(2));
                else if (t.StartsWith("z=", StringComparison.OrdinalIgnoreCase))
                    pz = D(t.Substring(2));
                else if (t.StartsWith("layer=", StringComparison.OrdinalIgnoreCase))
                {
                    if (!int.TryParse(t.Substring(6), out layer)) layer = 0;
                }
            }
            if (string.IsNullOrEmpty(instName))
                instName = Path.GetFileNameWithoutExtension(childPath);
            // The pipe protocol is space-tokenised: a refset/instance name with
            // a space would arrive pre-split and its tail silently ignored, so
            // reject up front with a clear message instead of NX's cryptic one.
            if (refset.IndexOf(' ') >= 0)
                return ErrJson("refset= must not contain spaces (tokenised pipe "
                    + "protocol); use e.g. MODEL");
            if (instName.IndexOf(' ') >= 0)
                return ErrJson("name= must not contain spaces (tokenised pipe protocol)");

            int before = CountRootChildren();
            NXOpen.Point3d origin = new NXOpen.Point3d(px, py, pz);
            NXOpen.Matrix3x3 orient = new NXOpen.Matrix3x3();
            orient.Xx = 1.0; orient.Yy = 1.0; orient.Zz = 1.0;   // identity rows

            NXOpen.Assemblies.Component comp = null;
            string addErr = "";
            NXOpen.PartLoadStatus load = null;
            try
            {
                comp = _part.ComponentAssembly.AddComponent(
                    childPath, refset, instName, origin, orient, layer, out load);
            }
            catch (Exception e)
            {
                addErr = e.Message;
            }
            string loadWarn = "";
            if (load != null)
            {
                try
                {
                    if (load.NumberUnloadedParts > 0)
                    {
                        var sb = new StringBuilder();
                        for (int i = 0; i < load.NumberUnloadedParts; i++)
                        {
                            if (i > 0) sb.Append("; ");
                            sb.Append(load.GetPartName(i) + " -> "
                                + load.GetStatusDescription(i));
                        }
                        loadWarn = sb.ToString();
                    }
                }
                catch (Exception e) { loadWarn = "load-status unreadable: " + e.Message; }
                try { load.Dispose(); } catch { }
            }
            if (comp == null)
                return ErrJson("add_component failed: "
                    + ((addErr.Length > 0) ? addErr : "AddComponent returned null"));

            // Pull the child geometry in right away (NX loads assembly
            // children structure-only by default). UF EnsureChildLoaded
            // throws "invalid OM object" on the component tag (probed
            // 2026-11-06), the managed prototype route works.
            string loadFix = "";
            try
            {
                NXOpen.BasePart childPart = comp.Prototype as NXOpen.BasePart;
                if (childPart != null)
                {
                    NXOpen.PartLoadStatus pls = childPart.LoadFully();
                    if (pls != null) { try { pls.Dispose(); } catch { } }
                    loadFix = "child fully loaded";
                }
            }
            catch (Exception el) { loadFix = "child load failed: " + el.Message; }

            int after = CountRootChildren();
            string jid = "";
            try { jid = comp.JournalIdentifier; } catch { }
            string shown = "";
            try { shown = comp.DisplayName; } catch { }
            if (string.IsNullOrEmpty(shown)) shown = instName;

            Log("add_component: '" + childPath + "' as '" + shown + "' children "
                + before + " -> " + after
                + ((loadWarn.Length > 0) ? " loadWarn=" + loadWarn : ""));
            if (after <= before && after >= 0)
                return ErrJson("add_component created no child (children "
                    + before + " -> " + after + ")");
            string msg = "component '" + shown + "' added (children " + before
                + " -> " + after + ")";
            if (loadFix.Length > 0) msg += "; " + loadFix;
            if (loadWarn.Length > 0) msg += "; load warning: " + loadWarn;
            var rs = new StringBuilder();
            rs.Append("{\"ok\":true,\"component\":\"").Append(Esc(shown));
            rs.Append("\",\"journal_id\":\"").Append(Esc(jid));
            rs.Append("\",\"part_path\":\"").Append(Esc(childPath));
            rs.Append("\",\"children\":").Append(after);
            rs.Append(",\"result\":\"").Append(Esc(msg)).Append("\"}");
            return rs.ToString();
        }
        catch (Exception e)
        {
            return ErrJson("add_component failed: " + e.Message);
        }
    }

    // Direct children of the assembly root, -1 when the tree is not walkable
    // (dangling components after failed re-links can throw in GetChildren).
    private static int CountRootChildren()
    {
        try
        {
            NXOpen.Assemblies.Component root = _part.ComponentAssembly.RootComponent;
            if (root == null) return 0;
            NXOpen.Assemblies.Component[] kids = root.GetChildren();
            return (kids == null) ? 0 : kids.Length;
        }
        catch (Exception e)
        {
            Log("count_root_children warn: " + e.Message);
            return -1;
        }
    }

    private static string ListAssembly(string[] parts)
    {
        try
        {
            _session = Session.GetSession();
            if (_part == null) return ErrJson("no active part; run nx_create_part first");
            var rows = new List<string>();
            int total = 0;
            NXOpen.Assemblies.Component root = _part.ComponentAssembly.RootComponent;
            if (root == null)
                return OkJsonList("rows", rows, "part has no components (not an assembly)");
            var qty = new Dictionary<string, int>();
            CountParts(root, qty);
            WalkComponent(root, 1, rows, ref total, qty);
            var sb = new StringBuilder();
            sb.Append("{\"ok\":true,\"rows\":[");
            for (int i = 0; i < rows.Count; i++)
            {
                if (i > 0) sb.Append(",");
                sb.Append(rows[i]);
            }
            sb.Append("],\"count\":").Append(total);
            sb.Append(",\"result\":\"").Append(Esc("assembly has " + total + " component instance(s)"));
            sb.Append("\"}");
            return sb.ToString();
        }
        catch (Exception e)
        {
            return ErrJson("list_assembly failed: " + e.Message);
        }
    }

    // ---- stock blank (毛坯, 2026-11-06) ---------------------------------
    // nx_create_stock <box|cyl> [body_id] [allow=a] [axis=x|y|z] [dia=d] [len=l] [ra=r] [aa=r]
    // Wraps the resolved body's bounding box in a machining blank:
    //   box = block, each side grown by `allow` (default 2 mm);
    //   cyl = cylinder around the cross-section DIAGONAL (covers bbox corners,
    //         slightly generous on round shafts - pass dia= for exact standard
    //         bar stock) along `axis` (default: longest bbox dimension, z
    //         preferred on ties for turned parts), length grown by `aa` at
    //         both ends, diameter by `ra` (both default to `allow`).
    // Reports stock vs part volume and the material utilization ratio
    // (part/stock) - the everyday process-engineering stock allowance check.
    // Route: UF_MODL_ask_bounding_box ([xmin,ymin,zmin,xmax,ymax,zmax] per
    // uf_modl_utilities.h) + UF_MODL_create_block1 / create_cylinder
    // (Nullsign = new target solid, string lengths in invariant culture) +
    // UF_MODL_ask_feat_body. Volume via MeasureManager (same unit matrix as
    // nx_mass_properties).
    private static double SolidsVolume(Body[] solids)
    {
        if (solids == null || solids.Length == 0) return 0.0;
        Unit massU = null, lenU = null, volU = null;
        try { massU = _part.UnitCollection.FindObject("Kilogram"); } catch { }
        try { lenU = _part.UnitCollection.FindObject("Millimeter"); } catch { }
        try { volU = _part.UnitCollection.FindObject("CubicMillimeter"); } catch { }
        if (massU == null || lenU == null || volU == null) return double.NaN;
        try
        {
            return _part.MeasureManager.NewMassProperties(
                new Unit[] { massU, lenU, volU }, 0.99, solids).Volume;
        }
        catch
        {
            try
            {
                return _part.MeasureManager.NewMassProperties(
                    new Unit[] { massU, lenU }, 0.99, solids).Volume;
            }
            catch { return double.NaN; }
        }
    }

    private static string CreateStock(string[] parts)
    {
        if (_part == null) return ErrJson("no active part");
        if (parts.Length < 2)
            return ErrJson("usage: nx_create_stock <box|cyl> [body_id] [allow=2] "
                + "[axis=x|y|z] [dia=d] [len=l] [ra=radial] [aa=axial]");
        try
        {
            _session = Session.GetSession();
            string mode = parts[1].Trim().ToLowerInvariant();
            if (mode != "box" && mode != "cyl")
                return ErrJson("mode must be box or cyl");
            string bodyArg = parts.Length > 2 && !parts[2].Contains("=")
                ? parts[2].Trim() : "";
            Body body = ResolveBody(bodyArg);

            double allow = 2.0, ra = -1.0, aa = -1.0, dia = -1.0, len = -1.0;
            string axis = "auto";
            for (int i = 2; i < parts.Length; i++)
            {
                string t = parts[i];
                if (t.StartsWith("allow=", StringComparison.OrdinalIgnoreCase)) allow = D(t.Substring(6));
                else if (t.StartsWith("ra=", StringComparison.OrdinalIgnoreCase)) ra = D(t.Substring(3));
                else if (t.StartsWith("aa=", StringComparison.OrdinalIgnoreCase)) aa = D(t.Substring(3));
                else if (t.StartsWith("dia=", StringComparison.OrdinalIgnoreCase)) dia = D(t.Substring(4));
                else if (t.StartsWith("len=", StringComparison.OrdinalIgnoreCase)) len = D(t.Substring(4));
                else if (t.StartsWith("axis=", StringComparison.OrdinalIgnoreCase)) axis = t.Substring(5).Trim().ToLowerInvariant();
            }
            if (allow < 0.0) return ErrJson("allow must be >= 0");

            // part volume BEFORE the stock exists (utilization denominator)
            List<Body> pre = new List<Body>();
            foreach (Body b in _part.Bodies.ToArray()) if (b.IsSolidBody) pre.Add(b);
            double partVol = SolidsVolume(pre.ToArray());
            int bodiesBefore = pre.Count;

            NXOpen.UF.UFSession uf = NXOpen.UF.UFSession.GetUFSession();
            double[] bb = new double[6];
            uf.Modl.AskBoundingBox(body.Tag, bb);
            double ex = bb[3] - bb[0], ey = bb[4] - bb[1], ez = bb[5] - bb[2];

            Tag featTag = Tag.Null;
            string desc = "";
            if (mode == "box")
            {
                double L = ex + 2 * allow, W = ey + 2 * allow, H = ez + 2 * allow;
                double[] corner = { bb[0] - allow, bb[1] - allow, bb[2] - allow };
                string[] lens = {
                    L.ToString("0.###", CultureInfo.InvariantCulture),
                    W.ToString("0.###", CultureInfo.InvariantCulture),
                    H.ToString("0.###", CultureInfo.InvariantCulture) };
                uf.Modl.CreateBlock1(NXOpen.UF.FeatureSigns.Nullsign, corner, lens, out featTag);
                desc = "block " + F(L) + "x" + F(W) + "x" + F(H) + " allowance=" + F(allow);
            }
            else
            {
                int ax;
                if (axis == "x") ax = 0;
                else if (axis == "y") ax = 1;
                else if (axis == "z") ax = 2;
                else
                {
                    // auto = longest bbox dimension; ties prefer z (turning axis),
                    // then x
                    double m = Math.Max(ex, Math.Max(ey, ez));
                    if (ez >= m - 1e-9) ax = 2;
                    else if (ex >= m - 1e-9) ax = 0;
                    else ax = 1;
                }
                double radial = ra >= 0.0 ? ra : allow;
                double axial = aa >= 0.0 ? aa : allow;
                double dd, ll;
                double[] origin = new double[3];
                double[] dir = new double[3];
                if (ax == 2)
                {
                    dd = (dia > 0 ? dia : Math.Sqrt(ex * ex + ey * ey)) + (dia > 0 ? 0 : 2 * radial);
                    ll = (len > 0 ? len : ez) + (len > 0 ? 0 : 2 * axial);
                    origin[0] = bb[0] + ex / 2.0; origin[1] = bb[1] + ey / 2.0; origin[2] = bb[2] - (len > 0 ? 0 : axial);
                    dir[2] = 1.0;
                }
                else if (ax == 0)
                {
                    dd = (dia > 0 ? dia : Math.Sqrt(ey * ey + ez * ez)) + (dia > 0 ? 0 : 2 * radial);
                    ll = (len > 0 ? len : ex) + (len > 0 ? 0 : 2 * axial);
                    origin[0] = bb[0] - (len > 0 ? 0 : axial); origin[1] = bb[1] + ey / 2.0; origin[2] = bb[2] + ez / 2.0;
                    dir[0] = 1.0;
                }
                else
                {
                    dd = (dia > 0 ? dia : Math.Sqrt(ex * ex + ez * ez)) + (dia > 0 ? 0 : 2 * radial);
                    ll = (len > 0 ? len : ey) + (len > 0 ? 0 : 2 * axial);
                    origin[0] = bb[0] + ex / 2.0; origin[1] = bb[1] - (len > 0 ? 0 : axial); origin[2] = bb[2] + ez / 2.0;
                    dir[1] = 1.0;
                }
                string dStr = dd.ToString("0.###", CultureInfo.InvariantCulture);
                string hStr = ll.ToString("0.###", CultureInfo.InvariantCulture);
                uf.Modl.CreateCylinder(NXOpen.UF.FeatureSigns.Nullsign, Tag.Null,
                    origin, hStr, dStr, dir, out featTag);
                string axName = ax == 0 ? "x" : (ax == 1 ? "y" : "z");
                desc = "cylinder d=" + F(dd) + " x " + F(ll) + " axis=" + axName
                    + " (dia covers bbox diagonal" + (dia > 0 ? "" : "; pass dia= for exact bar stock")
                    + ")";
            }

            // locate the new solid: UF_MODL_ask_feat_body -> tag -> Body object
            Tag stockTag = Tag.Null;
            try { uf.Modl.AskFeatBody(featTag, out stockTag); } catch { }
            Body stockBody = null;
            foreach (Body b in _part.Bodies.ToArray())
                if (stockTag != Tag.Null && b.Tag == stockTag) { stockBody = b; break; }
            if (stockBody == null)
            {
                // fallback: bodies count diff, take the last
                Body[] now = _part.Bodies.ToArray();
                if (now.Length > bodiesBefore) stockBody = now[now.Length - 1];
            }
            if (stockBody == null)
                return ErrJson("stock feature created (feat tag " + featTag + ") but no new body found");

            string bid = "";
            _bodyCounter++;
            bid = "BODY_" + _bodyCounter;
            RegisterBody(bid, stockBody);

            double stockVol = SolidsVolume(new Body[] { stockBody });
            double util = (stockVol > 0.0 && !double.IsNaN(stockVol) && !double.IsNaN(partVol))
                ? partVol / stockVol * 100.0 : double.NaN;
            string utilTxt = double.IsNaN(util)
                ? "utilization=n/a (volume unavailable)"
                : "utilization=" + util.ToString("0.#", CultureInfo.InvariantCulture) + "%";

            string res = "stock " + desc
                + "  stock_volume=" + stockVol.ToString("R", CultureInfo.InvariantCulture) + " mm^3"
                + "  part_volume=" + partVol.ToString("R", CultureInfo.InvariantCulture) + " mm^3"
                + "  " + utilTxt;

            return "{\"ok\":true"
                + ",\"body_id\":\"" + Esc(bid) + "\""
                + ",\"feature_tag\":" + featTag
                + ",\"stock_volume_mm3\":" + stockVol.ToString("R", CultureInfo.InvariantCulture)
                + ",\"part_volume_mm3\":" + partVol.ToString("R", CultureInfo.InvariantCulture)
                + ",\"utilization_pct\":" + (double.IsNaN(util) ? "null" : util.ToString("0.##", CultureInfo.InvariantCulture))
                + ",\"bbox_min\":[" + F(bb[0]) + "," + F(bb[1]) + "," + F(bb[2]) + "]"
                + ",\"bbox_max\":[" + F(bb[3]) + "," + F(bb[4]) + "," + F(bb[5]) + "]"
                + ",\"result\":\"" + Esc(res) + "\"}";
        }
        catch (Exception ex)
        {
            return ErrJson("create_stock failed: " + ex.Message
                + " (route: UF_MODL_create_block1/create_cylinder; check body_id and option values)");
        }
    }

    // ---- tabular note (表格注解, 2026-11-06) ----------------------------
    // nx_create_table <x> <y> [cw=w] [rh=h] [font=name] [header=0|1] <cells...>
    // cells = trailing tokens joined by space; rows split by '|', columns by
    // ',' (e.g. "孔号,直径,深度|1,8,15|2,10,20"). NO line breaks inside a cell
    // ('|' is the row separator) and no cell text starting with cw=/rh=/font=/
    // header= (they would be eaten as options - put text with '=' elsewhere).
    // HARD LIMITS: 1..50 rows, 1..5 COLUMNS (>=6 cols = NX12 UF_TABNOT
    // fatal e0434352 kills NX - shift-32 probe matrix at the guard below).
    // Route (2026-11-06 probe rounds 1-3, every step verified live):
    //   font=: part-level annotation defaults via SettingsManager
    //   .CreatePreferencesBuilder().AnnotationStyle.LetteringStyle
    //   .GeneralTextFont, applied BEFORE the table is created so its cells
    //   inherit. SIDE EFFECT: the part default lettering font stays changed
    //   for annotations created later in this session (ASCII unaffected).
    //   The per-object TableEditSettingsBuilder route is unverified-dead
    //   (prime suspect of the round-2 NX Fatal error; avoided).
    //   AskDefaultSectionPrefs + continuation_note=null -> UF_TABNOT_create
    //   (zeroed prefs fail "溢出方向无效"; the char* field must be NULL, not
    //    a marshaller-owned buffer). Rows/cols: CreateColumn/AddColumn(-1=
    //    append) + CreateRow/AddRow, optional AddHeaderRow(note,row,0) for
    //    header=1; AskCellAtRowCol. Cell text goes through the raw
    //    libufun.dll P/Invoke with explicit UTF-8 bytes: NX 12 stores UF
    //    strings as UTF-8, the .NET wrapper marshals String via the process
    //    ANSI codepage (GBK here), so CN text through the wrapper reaches NX
    //    as invalid UTF-8 and killed NX inside UF_TABNOT_set_cell_text with
    //    a Fatal error (round 2). The raw route round-trips 孔号 byte-exact
    //    (probe C step). The CellPrefs struct route is DEAD anyway - its
    //    int[3]/enum[] fields have no MarshalAs in the .NET wrapper.
    //   LIMITATION (probe rounds 4-7, 2026-11-06): only ASCII cell text
    //    RENDERS. CJK text is stored byte-correctly but renders as boxes
    //    (UTF-8) or blank (GBK) - the cell font cannot be switched: part
    //    prefs AnnotationStyle does not cascade into UF cells,
    //    TableEditSettingsBuilder AVs on UF-created tables (rounds 5/6,
    //    incl. with InheritSettingsFromPreferences first), CellPrefs struct
    //    marshal is dead, and a raw native-memory set_cell_prefs patch of
    //    text_font (round 7, offset 16) returns rc=0 but changes nothing -
    //    the NX-internal font byte mapping matches neither UTF-8 nor GBK.
    //    Keep cells ASCII (headers like NO/DIA/DEPTH); Chinese labels can be
    //    overlaid with nx_create_note at cell positions. The Python side
    //    rejects non-ASCII cells unless allow_cjk=1 is passed explicitly.
    // Verification: Tables before/after count + first-cell raw UTF-8 echo.
    private static string CreateTableCmd(string[] parts)
    {
        if (_part == null) return ErrJson("no active part");
        if (parts.Length < 4)
            return ErrJson("usage: nx_create_table <x> <y> [cw=20] [rh=6] [font=chinesef] "
                + "[header=1] <cells: rows '|' cols ','>");
        try
        {
            _session = Session.GetSession();
            double x = D(parts[1]), y = D(parts[2]);
            double cw = 20.0, rh = 6.0;
            string font = "";
            bool header = false;
            string headLoc = "";
            int i = 3;
            while (i < parts.Length)
            {
                string t = parts[i];
                if (t.StartsWith("cw=", StringComparison.OrdinalIgnoreCase)) { cw = D(t.Substring(3)); i++; }
                else if (t.StartsWith("rh=", StringComparison.OrdinalIgnoreCase)) { rh = D(t.Substring(3)); i++; }
                else if (t.StartsWith("font=", StringComparison.OrdinalIgnoreCase)) { font = t.Substring(5).Trim(); i++; }
                else if (t.StartsWith("header=", StringComparison.OrdinalIgnoreCase)) { header = t.Substring(7).Trim() == "1"; i++; }
                else if (t.StartsWith("head_loc=", StringComparison.OrdinalIgnoreCase)) { headLoc = t.Substring(9).Trim().ToLowerInvariant(); i++; }
                else break;
            }
            string cells = string.Join(" ", parts, i, parts.Length - i).Trim();
            if (cells.Length == 0)
                return ErrJson("missing cells spec (rows '|' cols ',') after options");

            string[] rowSpecs = cells.Split('|');
            int nRows = rowSpecs.Length;
            if (nRows < 1 || nRows > 50)
                return ErrJson("table needs 1..50 rows, got " + nRows);
            string[][] grid = new string[nRows][];
            int nCols = rowSpecs[0].Split(',').Length;
            for (int r = 0; r < nRows; r++)
            {
                grid[r] = rowSpecs[r].Split(',');
                if (grid[r].Length != nCols)
                    return ErrJson("ragged cells spec: row " + (r + 1) + " has "
                        + grid[r].Length + " cols, row 1 has " + nCols);
            }
            if (nCols < 1 || nCols > 5)
                // SHIFT 32 (2026-11-15) PROBE MATRIX - NX12 UF_TABNOT column
                // wall: >=6 columns kill NX with a modal "Fatal error /
                // Unhandled operating system exception: e0434352" (.NET CLR
                // exception) - the queued command never returns and the
                // session dies on OK. Bisection (work/ probe32*.prt rounds):
                // 5 cols OK incl. cw=30 (150mm) and realistic content,
                // 6 AND 7 cols crash at cw=15 (90mm) / cw=20, header=1 and
                // no-header, positions (10,10) and (210,200), simple and
                // real content. Rows are NOT the axis: 6 and 10 rows fine.
                // Width is NOT the axis. Pure column count >= 6. The old
                // 1..30 range was inherited dead code - no historical call
                // ever exceeded 3 columns, the wall was invisible until the
                // drawing-side inspection table needed 7.
                return ErrJson("table needs 1..5 columns, got " + nCols
                    + " - NX12 UF_TABNOT fatal-errors NX (e0434352) on >=6 "
                    + "column grids (probed 2026-11-15, any width/position/"
                    + "header); split the data into two tables, merge columns "
                    + "(e.g. value+tolerance in one cell) or keep <=5");

            DrawingSheet sheet = GetSheetToUse();
            int tablesBefore = 0;
            try { tablesBefore = _part.Annotations.Tables.ToArray().Length; } catch { }

            NXOpen.UF.UFSession uf = NXOpen.UF.UFSession.GetUFSession();

            // font first: part-level defaults so the new table's cells inherit
            // (chinesef renders both CJK and ASCII; the change persists for
            // annotations created later in this session - documented above)
            string fontMsg = "font=none";
            if (font.Length > 0)
            {
                string avail;
                int fid = FindCharacterFontByName(font, out avail);
                if (fid <= 0)
                {
                    try { fid = _part.Fonts.AddFont(font); }
                    catch (Exception af) { avail = avail + "; AddFont failed: " + af.Message; }
                }
                if (fid <= 0)
                    fontMsg = "font skipped: '" + font + "' not resolvable (table: " + avail + ")";
                else
                {
                    var sm = _part.SettingsManager;
                    var pb = sm.CreatePreferencesBuilder();
                    try
                    {
                        pb.AnnotationStyle.LetteringStyle.GeneralTextFont = fid;
                        pb.Commit();
                        fontMsg = "font=" + font + " (id " + fid + ") set as part annotation default";
                    }
                    finally { try { pb.Destroy(); } catch { } }
                }
            }

            var secPrefs = new NXOpen.UF.UFTabnot.SectionPrefs();
            try { uf.Tabnot.AskDefaultSectionPrefs(out secPrefs); }
            catch (Exception ep) { Log("tabnot default prefs: " + ep.Message); }
            secPrefs.continuation_note = null;   // char* field: pass NULL, not
                                                 // a marshaller-owned buffer
            // header row location: NX default is Below (header renders at the
            // BOTTOM of the table - the AskDefaultSectionPrefs dump showed
            // HeaderLocationBelow); head_loc=top moves it above the body
            // rows like a conventional table. SectionPrefs holds only
            // scalar fields, so patching the asked defaults is marshal-safe.
            // ONLY Below is usable: probed 2026-11-06 (batch2_tbl2.pdf matrix)
            // tables with HeaderLocation.Above DO NOT RENDER at all (the 3-row
            // top table vanished while the default-Below and top+header ones
            // rendered fine - another NX12 resident-environment render gap,
            // same family as blocked items 4/11). Reject top/none explicitly;
            // the patch code stays for journal-comparison experiments.
            if (headLoc == "top" || headLoc == "none")
                return ErrJson("head_loc=" + headLoc + " unusable: tables with "
                    + "HeaderLocation " + (headLoc == "top" ? "Above" : "None")
                    + " do NOT render in NX12 drafting (probed 2026-11-06, see "
                    + "受阻项调研档案 section 12); omit head_loc (Below "
                    + "is the NX default and renders correctly)");
            if (headLoc == "bottom")
                secPrefs.header_location = NXOpen.UF.UFTabnot.HeaderLocation.HeaderLocationBelow;
            Tag noteTag = Tag.Null;
            double[] origin = { x, y, 0.0 };
            uf.Tabnot.Create(ref secPrefs, origin, out noteTag);
            if (noteTag == Tag.Null)
                return ErrJson("UF_TABNOT_create returned a null tag");
            // UF_TABNOT_create emits a DEFAULT-SIZED template grid (probed
            // 2026-11-06: text landed in an appended corner cell of a ~6x8
            // template). Strip every default row/column first - removal
            // shifts indices, so always take index 0 until the asks fail.
            int stripped = 0;
            while (true)
            {
                Tag r;
                try { uf.Tabnot.AskNthRow(noteTag, 0, out r); }
                catch { break; }
                if (r == Tag.Null) break;
                uf.Tabnot.RemoveRow(r);
                stripped++;
                if (stripped > 100) break;
            }
            while (true)
            {
                Tag c;
                try { uf.Tabnot.AskNthColumn(noteTag, 0, out c); }
                catch { break; }
                if (c == Tag.Null) break;
                uf.Tabnot.RemoveColumn(c);
                stripped++;
                if (stripped > 200) break;
            }

            Tag[] colTags = new Tag[nCols];
            for (int c = 0; c < nCols; c++)
            {
                Tag col;
                uf.Tabnot.CreateColumn(cw, out col);
                uf.Tabnot.AddColumn(noteTag, col, -1);
                colTags[c] = col;
            }
            Tag[] rowTags = new Tag[nRows];
            for (int r = 0; r < nRows; r++)
            {
                Tag row;
                uf.Tabnot.CreateRow(rh, out row);
                if (r == 0 && header) uf.Tabnot.AddHeaderRow(noteTag, row, 0);
                else uf.Tabnot.AddRow(noteTag, row, -1);
                rowTags[r] = row;
            }
            int filled = 0;
            Tag cell00 = Tag.Null;
            for (int r = 0; r < nRows; r++)
                for (int c = 0; c < nCols; c++)
                {
                    Tag cell;
                    uf.Tabnot.AskCellAtRowCol(rowTags[r], colTags[c], out cell);
                    // UTF-8 bytes + NUL through the raw libufun entry point -
                    // the .NET wrapper's GBK marshaling kills NX on CJK text
                    byte[] txt = Encoding.UTF8.GetBytes(grid[r][c]);
                    byte[] buf = new byte[txt.Length + 1];
                    Array.Copy(txt, buf, txt.Length);
                    int rc = UFTabnotSetCellTextRaw((int)(object)cell, buf);
                    if (rc != 0)
                        throw new Exception("UF_TABNOT_set_cell_text rc=" + rc
                            + " at cell (" + r + "," + c + ")");
                    if (filled == 0) cell00 = cell;
                    filled++;
                }
            string cellEcho = "";
            try
            {
                IntPtr p;
                int rc = UFTabnotAskCellTextRaw((int)(object)cell00, out p);
                if (rc == 0) cellEcho = Utf8ToString(p);
                else cellEcho = "(ask rc=" + rc + ")";
            }
            catch (Exception et) { cellEcho = "(ask_cell_text: " + et.Message + ")"; }

            uf.Tabnot.Update(noteTag);
            try { _part.DrawingSheets.RefreshCurrentSheet(); } catch { }
            int tablesAfter = tablesBefore;
            try { tablesAfter = _part.Annotations.Tables.ToArray().Length; } catch { }

            string res = "table " + nRows + "x" + nCols + " created at (" + F(x) + "," + F(y)
                + ") cells=" + filled + " stripped=" + stripped
                + " tables " + tablesBefore + "->" + tablesAfter
                + " first_cell=\"" + cellEcho + "\" " + fontMsg;
            return "{\"ok\":true"
                + ",\"note_tag\":" + noteTag
                + ",\"rows\":" + nRows
                + ",\"cols\":" + nCols
                + ",\"tables_after\":" + tablesAfter
                + ",\"cell_echo\":\"" + Esc(cellEcho) + "\""
                + ",\"font\":\"" + Esc(fontMsg) + "\""
                + ",\"result\":\"" + Esc(res) + "\"}";
        }
        catch (Exception ex)
        {
            return ErrJson("create_table failed: " + ex.Message
                + " (a drawing sheet must exist; cells rows '|' cols ',')");
        }
    }

    // nx_probe_tabnot <x> <y> — step-by-step UF_TABNOT sequence probe (2026-11-06).
    // The composite nx_create_table failed with NX "内存访问违例"; this probe
    // runs each UF call in its own try/catch and reports which step AVs, with
    // a SectionPrefs field dump (suspect: the char* continuation_note field
    // round-trip through the .NET wrapper). C# 5: no local functions, so the
    // step runner is a class-level static.
    private static void ProbeStep(List<string> steps, string name, Action act)
    {
        try { act(); steps.Add(name + ": ok"); }
        catch (Exception e) { steps.Add(name + ": FAIL " + e.Message); }
    }

    private static string ProbeTabnot(string[] parts)
    {
        if (parts.Length < 3)
            return ErrJson("usage: nx_probe_tabnot <x> <y>");
        List<string> steps = new List<string>();
        try
        {
            _session = Session.GetSession();
            double x = D(parts[1]), y = D(parts[2]);
            NXOpen.UF.UFSession uf = NXOpen.UF.UFSession.GetUFSession();
            GetSheetToUse();

            var prefs = new NXOpen.UF.UFTabnot.SectionPrefs();
            ProbeStep(steps, "ask_default_prefs",
                () => uf.Tabnot.AskDefaultSectionPrefs(out prefs));
            steps.Add(string.Format(CultureInfo.InvariantCulture,
                "prefs: header_loc={0} max_h={1} overflow_dir={2} overflow_sp={3} attach={4} dbl_border={5} border_w={6} disp_cont={7} cont_note={8}",
                prefs.header_location, prefs.max_height, prefs.overflow_direction,
                prefs.overflow_spacing, prefs.attach_point, prefs.use_double_width_border,
                prefs.border_width, prefs.display_continuation_note,
                prefs.continuation_note == null ? "<null>" : ("\"" + prefs.continuation_note + "\"")));
            double[] origin = { x, y, 0.0 };
            Tag noteTag = Tag.Null;
            // variant A: pass the asked prefs as-is (continuation_note holds a
            // string the marshaller will re-allocate + free after the call)
            Tag variantA = Tag.Null;
            ProbeStep(steps, "create_with_prefs",
                () => uf.Tabnot.Create(ref prefs, origin, out variantA));
            steps.Add("note_tag_A=" + variantA);
            if (variantA == Tag.Null)
            {
                // variant B: zeroed prefs with continuation_note nulled
                var zero = new NXOpen.UF.UFTabnot.SectionPrefs();
                zero.continuation_note = null;
                ProbeStep(steps, "create_zero_prefs",
                    () => uf.Tabnot.Create(ref zero, origin, out noteTag));
                steps.Add("note_tag_B=" + noteTag);
            }
            else
            {
                noteTag = variantA;
                // variant C: same as A but with continuation_note nulled first
                prefs.continuation_note = null;
                Tag variantC = Tag.Null;
                ProbeStep(steps, "create_with_prefs_null_note",
                    () => uf.Tabnot.Create(ref prefs, origin, out variantC));
                steps.Add("note_tag_C=" + variantC);
            }
            if (noteTag == Tag.Null) return OkJsonList("steps", steps, "probe done");
            Tag col = Tag.Null;
            ProbeStep(steps, "create_column", () => uf.Tabnot.CreateColumn(20.0, out col));
            ProbeStep(steps, "add_column", () => uf.Tabnot.AddColumn(noteTag, col, -1));
            Tag row = Tag.Null;
            ProbeStep(steps, "create_row", () => uf.Tabnot.CreateRow(6.0, out row));
            ProbeStep(steps, "add_header_row", () => uf.Tabnot.AddHeaderRow(noteTag, row, 0));
            Tag row2 = Tag.Null;
            ProbeStep(steps, "create_row2", () => uf.Tabnot.CreateRow(6.0, out row2));
            ProbeStep(steps, "add_row2", () => uf.Tabnot.AddRow(noteTag, row2, -1));
            Tag cell = Tag.Null;
            ProbeStep(steps, "ask_cell", () => uf.Tabnot.AskCellAtRowCol(row, col, out cell));
            steps.Add("cell_tag=" + cell);
            ProbeStep(steps, "set_cell_text", () => uf.Tabnot.SetCellText(cell, "OP 10"));
            string back = null;
            ProbeStep(steps, "ask_cell_text", () => uf.Tabnot.AskCellText(cell, out back));
            steps.Add("cell_text=" + (back == null ? "<null>" : "\"" + back + "\""));
            ProbeStep(steps, "update", () => uf.Tabnot.Update(noteTag));
            int nTab = -1;
            try { nTab = _part.Annotations.Tables.ToArray().Length; } catch { }
            steps.Add("tables_count=" + nTab);

            // ---- round 2: the two suspects the composite hit and round 1
            // didn't cover - Chinese cell text and the per-object font route.
            Tag note2 = Tag.Null;
            var zero2 = new NXOpen.UF.UFTabnot.SectionPrefs();
            zero2.continuation_note = null;
            ProbeStep(steps, "cn_create", () => uf.Tabnot.Create(ref zero2, origin, out note2));
            Tag col2 = Tag.Null, rowc = Tag.Null, cell2 = Tag.Null;
            ProbeStep(steps, "cn_create_column", () => uf.Tabnot.CreateColumn(20.0, out col2));
            ProbeStep(steps, "cn_add_column", () => uf.Tabnot.AddColumn(note2, col2, -1));
            ProbeStep(steps, "cn_create_row", () => uf.Tabnot.CreateRow(6.0, out rowc));
            ProbeStep(steps, "cn_add_row", () => uf.Tabnot.AddRow(note2, rowc, -1));
            ProbeStep(steps, "cn_ask_cell", () => uf.Tabnot.AskCellAtRowCol(rowc, col2, out cell2));
            ProbeStep(steps, "cn_set_text", () => uf.Tabnot.SetCellText(cell2, "孔号"));
            string backCn = null;
            ProbeStep(steps, "cn_ask_text", () => uf.Tabnot.AskCellText(cell2, out backCn));
            steps.Add("cn_text=" + (backCn == null
                ? "<null>"
                : "\"" + backCn + "\" len=" + backCn.Length
                  + " bytes=" + Encoding.UTF8.GetBytes(backCn).Length));
            ProbeStep(steps, "cn_update", () => uf.Tabnot.Update(note2));

            // font route: SettingsManager.CreateTableEditSettingsBuilder on the
            // newest Table object (count diff), TableLettering.GeneralTextFont
            NXOpen.Annotations.Table tObj = null;
            try
            {
                NXOpen.Annotations.Table[] tabs = _part.Annotations.Tables.ToArray();
                if (tabs.Length > 0) tObj = tabs[tabs.Length - 1];
            }
            catch { }
            steps.Add("font_obj=" + (tObj == null ? "<none>" : tObj.JournalIdentifier));
            if (tObj != null)
            {
                string avail;
                int fid = FindCharacterFontByName("chinesef", out avail);
                steps.Add("font_lookup_id=" + fid);
                if (fid <= 0)
                {
                    int fid2 = 0;
                    try { fid2 = _part.Fonts.AddFont("chinesef"); }
                    catch (Exception af2) { steps.Add("font_addfont: FAIL " + af2.Message); }
                    fid = fid2;
                    steps.Add("font_addfont_id=" + fid);
                }
                if (fid > 0)
                {
                    try
                    {
                        var sm = _part.SettingsManager;
                        var stb = sm.CreateTableEditSettingsBuilder(new DisplayableObject[] { tObj });
                        try
                        {
                            stb.TableLettering.GeneralTextFont = fid;
                            ProbeStep(steps, "font_commit", () => stb.Commit());
                        }
                        finally { try { stb.Destroy(); } catch { } }
                    }
                    catch (Exception se) { steps.Add("font_builder: FAIL " + se.Message); }
                }
            }
            return OkJsonList("steps", steps, "probe done");
        }
        catch (Exception ex)
        {
            steps.Add("outer: " + ex.Message);
            return OkJsonList("steps", steps, "probe done with outer error");
        }
    }

    // ---- native UF P/Invoke (UTF-8 safe cell text) -----------------------
    // The .NET UF wrapper marshals String with the process ANSI codepage (GBK
    // here): CN text reaches NX as invalid UTF-8 and killed NX with a Fatal
    // error inside UF_TABNOT_set_cell_text (2026-11-06 probe round 2). These
    // raw entry points let us hand NX exactly the bytes we choose (UTF-8,
    // which is what NX 12 stores internally - ASCII round-trips proved the
    // transport, only the CN codepage conversion was broken). NXOpen.Tag is
    // an Int32-backed enum (NXOpen.Utilities.dll), so the raw tag travels as
    // int; x64 has a single calling convention so cdecl/stdcall is moot.
    [DllImport("libufun.dll", EntryPoint = "UF_TABNOT_set_cell_text")]
    private static extern int UFTabnotSetCellTextRaw(int cellTag, byte[] utf8Text);

    [DllImport("libufun.dll", EntryPoint = "UF_TABNOT_ask_cell_text")]
    private static extern int UFTabnotAskCellTextRaw(int cellTag, out IntPtr textPtr);

    [DllImport("libufun.dll", EntryPoint = "UF_free")]
    private static extern void UFFreeRaw(IntPtr p);

    private static string Utf8ToString(IntPtr p)
    {
        if (p == IntPtr.Zero) return "";
        int n = 0;
        while (Marshal.ReadByte(p, n) != 0) n++;
        byte[] buf = new byte[n];
        Marshal.Copy(p, buf, 0, n);
        UFFreeRaw(p);
        return Encoding.UTF8.GetString(buf);
    }

    private static string ProbeTabnot2(string[] parts)
    {
        if (parts.Length < 3)
            return ErrJson("usage: nx_probe_tabnot2 <x> <y>");
        List<string> steps = new List<string>();
        try
        {
            _session = Session.GetSession();
            double x = D(parts[1]), y = D(parts[2]);
            NXOpen.UF.UFSession uf = NXOpen.UF.UFSession.GetUFSession();
            GetSheetToUse();

            var zero = new NXOpen.UF.UFTabnot.SectionPrefs();
            // asked defaults, continuation_note nulled (zeroed prefs fail with
            // "溢出方向无效"; the .NET round-trip of the char* field was the
            // remaining doubt - ask defaults then null just that field)
            try { uf.Tabnot.AskDefaultSectionPrefs(out zero); }
            catch (Exception ep) { Log("probe2 ask prefs: " + ep.Message); }
            zero.continuation_note = null;
            Tag note2 = Tag.Null;
            Tag colT = Tag.Null, rowT = Tag.Null, cellT = Tag.Null;
            Log("probe2 A: create begin");
            ProbeStep(steps, "A_create_col_row_cell", () =>
            {
                uf.Tabnot.Create(ref zero, new double[] { x, y, 0.0 }, out note2);
                uf.Tabnot.CreateColumn(20.0, out colT);
                uf.Tabnot.AddColumn(note2, colT, -1);
                uf.Tabnot.CreateRow(6.0, out rowT);
                uf.Tabnot.AddRow(note2, rowT, -1);
                uf.Tabnot.AskCellAtRowCol(rowT, colT, out cellT);
            });
            Log("probe2 A3 done: cell=" + cellT + " row=" + rowT + " col=" + colT);

            // B: raw UTF-8 set (the fix under test)
            Log("probe2 B: raw utf8 set begin");
            ProbeStep(steps, "B_set_utf8", () =>
            {
                byte[] bytes = Encoding.UTF8.GetBytes("孔号");
                byte[] buf = new byte[bytes.Length + 1];
                Array.Copy(bytes, buf, bytes.Length);
                int rc = UFTabnotSetCellTextRaw((int)(object)cellT, buf);
                if (rc != 0) throw new Exception("UF_TABNOT_set_cell_text rc=" + rc);
            });
            Log("probe2 B done");

            // C: raw ask back, decode UTF-8
            Log("probe2 C: raw utf8 ask begin");
            ProbeStep(steps, "C_ask_utf8", () =>
            {
                IntPtr p;
                int rc = UFTabnotAskCellTextRaw((int)(object)cellT, out p);
                if (rc != 0) throw new Exception("UF_TABNOT_ask_cell_text rc=" + rc);
                string s = Utf8ToString(p);
                steps.Add("C_text=" + s + " utf8bytes=" + Encoding.UTF8.GetByteCount(s));
            });
            Log("probe2 C done");

            // D: part-level annotation style font (safe candidate first)
            Log("probe2 D: preferences font begin");
            ProbeStep(steps, "D_prefs_font", () =>
            {
                string avail;
                int fid = FindCharacterFontByName("chinesef", out avail);
                if (fid <= 0) fid = _part.Fonts.AddFont("chinesef");
                if (fid <= 0) throw new Exception("no font id (table: " + avail + ")");
                var sm = _part.SettingsManager;
                var pb = sm.CreatePreferencesBuilder();
                try
                {
                    pb.AnnotationStyle.LetteringStyle.GeneralTextFont = fid;
                    pb.Commit();
                }
                finally { try { pb.Destroy(); } catch { } }
                steps.Add("D_font_id=" + fid);
            });
            Log("probe2 D done");

            // E: update
            ProbeStep(steps, "E_update", () => uf.Tabnot.Update(note2));
            Log("probe2 E done");

            // (F, the per-object TableEditSettingsBuilder route, is NOT probed:
            //  it is the prime fatal-error suspect from round 2 and D covers
            //  the feature. Left unverified-dead, see 受阻项调研档案.)
            return OkJsonList("steps", steps, "probe2 done");
        }
        catch (Exception ex)
        {
            steps.Add("outer: " + ex.Message);
            Log("probe2 outer: " + ex.Message);
            return OkJsonList("steps", steps, "probe2 done with outer error");
        }
    }

    // nx_probe_tabnot3 — encoding A/B for cell text rendering (2026-11-06).
    // Round-3 echo round-trips were byte-identical yet the PDF renders CJK
    // cells as boxes/mojibake: NX stores the bytes but its render/text
    // engine interprets them in another encoding. This probe writes the SAME
    // text twice (UTF-8 bytes vs GBK=936 bytes) plus an ASCII control, then
    // the caller exports the sheet to PDF for an eyeball verdict.
    private static string ProbeTabnot3(string[] parts)
    {
        List<string> steps = new List<string>();
        try
        {
            _session = Session.GetSession();
            NXOpen.UF.UFSession uf = NXOpen.UF.UFSession.GetUFSession();
            GetSheetToUse();

            string text = "孔号直径";
            double[,] pos = { { 30.0, 260.0 }, { 30.0, 220.0 }, { 30.0, 180.0 } };
            string[] names = { "utf8", "gbk", "ascii" };
            for (int t = 0; t < 3; t++)
            {
                var prefs = new NXOpen.UF.UFTabnot.SectionPrefs();
                try { uf.Tabnot.AskDefaultSectionPrefs(out prefs); }
                catch (Exception ep) { steps.Add("ask" + t + ": " + ep.Message); }
                prefs.continuation_note = null;
                Tag note = Tag.Null;
                uf.Tabnot.Create(ref prefs,
                    new double[] { pos[t, 0], pos[t, 1], 0.0 }, out note);
                Tag col, row, cell;
                uf.Tabnot.CreateColumn(30.0, out col);
                uf.Tabnot.AddColumn(note, col, -1);
                uf.Tabnot.CreateRow(6.0, out row);
                uf.Tabnot.AddRow(note, row, -1);
                uf.Tabnot.AskCellAtRowCol(row, col, out cell);
                byte[] bytes;
                if (t == 0) bytes = Encoding.UTF8.GetBytes(text);
                else if (t == 1) bytes = Encoding.GetEncoding(936).GetBytes(text);
                else bytes = Encoding.ASCII.GetBytes("OK-" + t);
                byte[] buf = new byte[bytes.Length + 1];
                Array.Copy(bytes, buf, bytes.Length);
                int rc = UFTabnotSetCellTextRaw((int)(object)cell, buf);
                steps.Add(names[t] + ": tag=" + note + " rc=" + rc + " bytes=" + bytes.Length);
                uf.Tabnot.Update(note);
            }
            return OkJsonList("steps", steps, "probe3 done");
        }
        catch (Exception ex)
        {
            steps.Add("outer: " + ex.Message);
            return OkJsonList("steps", steps, "probe3 done with outer error");
        }
    }

    // nx_probe_tabnot4 — geometry fix + font + UTF-8/GBK render matrix
    // (2026-11-06). Round-4 found UF_TABNOT_create emits a DEFAULT-SIZED
    // template (extra rows/cols); the fix strips them via AskNthRow/Column +
    // RemoveRow/Column before adding ours. Font: part prefs chinesef set
    // BEFORE creation. Encoding A/B: same CN text as UTF-8 vs GBK bytes.
    private static string ProbeTabnot4(string[] parts)
    {
        List<string> steps = new List<string>();
        try
        {
            _session = Session.GetSession();
            NXOpen.UF.UFSession uf = NXOpen.UF.UFSession.GetUFSession();
            GetSheetToUse();

            // font first (part defaults)
            string avail;
            int fid = FindCharacterFontByName("chinesef", out avail);
            if (fid <= 0) fid = _part.Fonts.AddFont("chinesef");
            steps.Add("font_id=" + fid);
            var sm = _part.SettingsManager;
            var pb = sm.CreatePreferencesBuilder();
            try
            {
                pb.AnnotationStyle.LetteringStyle.GeneralTextFont = fid;
                pb.Commit();
            }
            finally { try { pb.Destroy(); } catch { } }

            double[,] pos = { { 30.0, 260.0 }, { 30.0, 220.0 }, { 30.0, 180.0 } };
            string[] names = { "utf8", "gbk", "ascii" };
            for (int t = 0; t < 3; t++)
            {
                var prefs = new NXOpen.UF.UFTabnot.SectionPrefs();
                try { uf.Tabnot.AskDefaultSectionPrefs(out prefs); }
                catch (Exception ep) { steps.Add("ask" + t + ": " + ep.Message); }
                prefs.continuation_note = null;
                Tag note = Tag.Null;
                uf.Tabnot.Create(ref prefs,
                    new double[] { pos[t, 0], pos[t, 1], 0.0 }, out note);
                // strip the default template rows/cols (index 0 until empty;
                // removal shifts the indices so always take the first)
                int stripped = 0;
                while (true)
                {
                    Tag r;
                    try { uf.Tabnot.AskNthRow(note, 0, out r); }
                    catch { break; }
                    if (r == Tag.Null) break;
                    uf.Tabnot.RemoveRow(r);
                    stripped++;
                    if (stripped > 100) break;
                }
                while (true)
                {
                    Tag c;
                    try { uf.Tabnot.AskNthColumn(note, 0, out c); }
                    catch { break; }
                    if (c == Tag.Null) break;
                    uf.Tabnot.RemoveColumn(c);
                    stripped++;
                    if (stripped > 200) break;
                }
                // 2 cols x 2 rows
                Tag c1, c2;
                uf.Tabnot.CreateColumn(30.0, out c1);
                uf.Tabnot.AddColumn(note, c1, -1);
                uf.Tabnot.CreateColumn(30.0, out c2);
                uf.Tabnot.AddColumn(note, c2, -1);
                Tag r1, r2;
                uf.Tabnot.CreateRow(6.0, out r1);
                uf.Tabnot.AddRow(note, r1, -1);
                uf.Tabnot.CreateRow(6.0, out r2);
                uf.Tabnot.AddRow(note, r2, -1);
                string text = "孔号";
                for (int i = 0; i < 2; i++)
                {
                    Tag cell;
                    uf.Tabnot.AskCellAtRowCol(i == 0 ? r1 : r2, c1, out cell);
                    byte[] bytes;
                    if (t == 0) bytes = Encoding.UTF8.GetBytes(text);
                    else if (t == 1) bytes = Encoding.GetEncoding(936).GetBytes(text);
                    else bytes = Encoding.ASCII.GetBytes("OK-" + i);
                    byte[] buf = new byte[bytes.Length + 1];
                    Array.Copy(bytes, buf, bytes.Length);
                    int rc = UFTabnotSetCellTextRaw((int)(object)cell, buf);
                    steps.Add(names[t] + ": rc=" + rc + " stripped=" + stripped);
                }
                uf.Tabnot.Update(note);
            }
            return OkJsonList("steps", steps, "probe4 done");
        }
        catch (Exception ex)
        {
            steps.Add("outer: " + ex.Message);
            return OkJsonList("steps", steps, "probe4 done with outer error");
        }
    }

    // nx_probe_tabnot5/6 — per-object font retry (round 6 adds Inherit*) + encoding matrix (2026-11-06).
    // Round-4: geometry fixed (strip defaults), part-prefs font did NOT
    // cascade into UF-created cells (UTF-8 = boxes, GBK = blank). Round-2's
    // "fatal" TableEditSettingsBuilder suspect is re-tried here because the
    // round-3 conviction showed the wrapper's GBK-marshaled CN text was the
    // real killer running BEFORE the font steps. Text now goes in via the
    // raw UTF-8/GBK P/Invoke (safe), so any fatal this time is the builder.
    private static string ProbeTabnot5(string[] parts)
    {
        List<string> steps = new List<string>();
        try
        {
            _session = Session.GetSession();
            NXOpen.UF.UFSession uf = NXOpen.UF.UFSession.GetUFSession();
            GetSheetToUse();

            double[,] pos = { { 30.0, 260.0 }, { 30.0, 220.0 }, { 30.0, 180.0 } };
            string[] names = { "utf8", "gbk", "ascii" };
            for (int t = 0; t < 3; t++)
            {
                var prefs = new NXOpen.UF.UFTabnot.SectionPrefs();
                try { uf.Tabnot.AskDefaultSectionPrefs(out prefs); }
                catch (Exception ep) { steps.Add("ask" + t + ": " + ep.Message); }
                prefs.continuation_note = null;
                Tag note = Tag.Null;
                uf.Tabnot.Create(ref prefs,
                    new double[] { pos[t, 0], pos[t, 1], 0.0 }, out note);
                int stripped = 0;
                while (true)
                {
                    Tag r;
                    try { uf.Tabnot.AskNthRow(note, 0, out r); }
                    catch { break; }
                    if (r == Tag.Null) break;
                    uf.Tabnot.RemoveRow(r);
                    stripped++;
                    if (stripped > 100) break;
                }
                while (true)
                {
                    Tag c;
                    try { uf.Tabnot.AskNthColumn(note, 0, out c); }
                    catch { break; }
                    if (c == Tag.Null) break;
                    uf.Tabnot.RemoveColumn(c);
                    stripped++;
                    if (stripped > 200) break;
                }
                Tag c1, c2, r1, r2;
                uf.Tabnot.CreateColumn(30.0, out c1);
                uf.Tabnot.AddColumn(note, c1, -1);
                uf.Tabnot.CreateColumn(30.0, out c2);
                uf.Tabnot.AddColumn(note, c2, -1);
                uf.Tabnot.CreateRow(6.0, out r1);
                uf.Tabnot.AddRow(note, r1, -1);
                uf.Tabnot.CreateRow(6.0, out r2);
                uf.Tabnot.AddRow(note, r2, -1);
                string text = "孔号";
                for (int i = 0; i < 2; i++)
                {
                    Tag cell;
                    uf.Tabnot.AskCellAtRowCol(i == 0 ? r1 : r2, c1, out cell);
                    byte[] bytes;
                    if (t == 0) bytes = Encoding.UTF8.GetBytes(text);
                    else if (t == 1) bytes = Encoding.GetEncoding(936).GetBytes(text);
                    else bytes = Encoding.ASCII.GetBytes("OK-" + i);
                    byte[] buf = new byte[bytes.Length + 1];
                    Array.Copy(bytes, buf, bytes.Length);
                    int rc = UFTabnotSetCellTextRaw((int)(object)cell, buf);
                    steps.Add(names[t] + ": set rc=" + rc);
                }
                uf.Tabnot.Update(note);

                // per-object font: find the new Table object via count diff.
                // Round-5 AV'd on the naked builder; journal recordings always
                // call an Inherit* first to initialize the builder state, so
                // try InheritSettingsFromPreferences before touching the font.
                Log("probe6 editsettings begin t=" + t);
                NXOpen.Annotations.Table[] tabs = _part.Annotations.Tables.ToArray();
                NXOpen.Annotations.Table tObj = tabs[tabs.Length - 1];
                string avail;
                int fid = FindCharacterFontByName("chinesef", out avail);
                if (fid <= 0) fid = _part.Fonts.AddFont("chinesef");
                var sm = _part.SettingsManager;
                var stb = sm.CreateTableEditSettingsBuilder(new DisplayableObject[] { tObj });
                try
                {
                    ProbeStep(steps, names[t] + ": inherit_prefs",
                        () => stb.InheritSettingsFromPreferences());
                    ProbeStep(steps, names[t] + ": set_font", () =>
                        stb.TableLettering.GeneralTextFont = fid);
                    ProbeStep(steps, names[t] + ": commit", () => stb.Commit());
                }
                finally { try { stb.Destroy(); } catch { } }
                Log("probe6 editsettings done t=" + t);
            }
            return OkJsonList("steps", steps, "probe6 done");
        }
        catch (Exception ex)
        {
            steps.Add("outer: " + ex.Message);
            Log("probe6 outer: " + ex.Message);
            return OkJsonList("steps", steps, "probe6 done with outer error");
        }
    }

    // Raw native-memory UF_TABNOT cell prefs (2026-11-06): the .NET wrapper
    // struct marshal is dead (inline int[3]/enum[] fields, no MarshalAs), but
    // ask_default_cell_prefs fills a caller buffer with self-consistent
    // defaults - we only patch the 4-byte text_font at offset 16 (the first
    // five fields are sequential 4-byte ints: format/precision/is_a_formula/
    // zero_display/text_font) and push it back through the raw entry points.
    [DllImport("libufun.dll", EntryPoint = "UF_TABNOT_ask_default_cell_prefs")]
    private static extern int UFTabnotAskDefaultCellPrefsRaw(IntPtr prefs);

    [DllImport("libufun.dll", EntryPoint = "UF_TABNOT_set_cell_prefs")]
    private static extern int UFTabnotSetCellPrefsRaw(int cellTag, IntPtr prefs);

    private static string ProbeTabnot7(string[] parts)
    {
        List<string> steps = new List<string>();
        try
        {
            _session = Session.GetSession();
            NXOpen.UF.UFSession uf = NXOpen.UF.UFSession.GetUFSession();
            GetSheetToUse();
            string avail;
            int fid = FindCharacterFontByName("chinesef", out avail);
            if (fid <= 0) fid = _part.Fonts.AddFont("chinesef");
            steps.Add("font_id=" + fid);

            double[,] pos = { { 30.0, 260.0 }, { 30.0, 220.0 }, { 30.0, 180.0 } };
            string[] names = { "utf8", "gbk", "ascii" };
            for (int t = 0; t < 3; t++)
            {
                var prefs = new NXOpen.UF.UFTabnot.SectionPrefs();
                try { uf.Tabnot.AskDefaultSectionPrefs(out prefs); }
                catch (Exception ep) { steps.Add("ask" + t + ": " + ep.Message); }
                prefs.continuation_note = null;
                Tag note = Tag.Null;
                uf.Tabnot.Create(ref prefs,
                    new double[] { pos[t, 0], pos[t, 1], 0.0 }, out note);
                int stripped = 0;
                while (true)
                {
                    Tag r;
                    try { uf.Tabnot.AskNthRow(note, 0, out r); }
                    catch { break; }
                    if (r == Tag.Null) break;
                    uf.Tabnot.RemoveRow(r);
                    stripped++;
                    if (stripped > 100) break;
                }
                while (true)
                {
                    Tag c;
                    try { uf.Tabnot.AskNthColumn(note, 0, out c); }
                    catch { break; }
                    if (c == Tag.Null) break;
                    uf.Tabnot.RemoveColumn(c);
                    stripped++;
                    if (stripped > 200) break;
                }
                Tag c1, c2, r1, r2;
                uf.Tabnot.CreateColumn(30.0, out c1);
                uf.Tabnot.AddColumn(note, c1, -1);
                uf.Tabnot.CreateColumn(30.0, out c2);
                uf.Tabnot.AddColumn(note, c2, -1);
                uf.Tabnot.CreateRow(6.0, out r1);
                uf.Tabnot.AddRow(note, r1, -1);
                uf.Tabnot.CreateRow(6.0, out r2);
                uf.Tabnot.AddRow(note, r2, -1);
                string text = "孔号";
                for (int i = 0; i < 2; i++)
                {
                    Tag cell;
                    uf.Tabnot.AskCellAtRowCol(i == 0 ? r1 : r2, c1, out cell);
                    byte[] bytes;
                    if (t == 0) bytes = Encoding.UTF8.GetBytes(text);
                    else if (t == 1) bytes = Encoding.GetEncoding(936).GetBytes(text);
                    else bytes = Encoding.ASCII.GetBytes("OK-" + i);
                    byte[] buf = new byte[bytes.Length + 1];
                    Array.Copy(bytes, buf, bytes.Length);
                    int rc = UFTabnotSetCellTextRaw((int)(object)cell, buf);
                    // patch cell prefs: text_font = chinesef (offset 16)
                    IntPtr mem = Marshal.AllocHGlobal(512);
                    try
                    {
                        int arc = UFTabnotAskDefaultCellPrefsRaw(mem);
                        if (arc != 0)
                        {
                            steps.Add(names[t] + ": ask_prefs rc=" + arc);
                        }
                        else
                        {
                            Marshal.WriteInt32(mem, 16, fid);
                            int src = UFTabnotSetCellPrefsRaw((int)(object)cell, mem);
                            steps.Add(names[t] + ": set rc=" + rc + " prefs_rc=" + src);
                        }
                    }
                    finally { Marshal.FreeHGlobal(mem); }
                }
                uf.Tabnot.Update(note);
            }
            return OkJsonList("steps", steps, "probe7 done");
        }
        catch (Exception ex)
        {
            steps.Add("outer: " + ex.Message);
            Log("probe7 outer: " + ex.Message);
            return OkJsonList("steps", steps, "probe7 done with outer error");
        }
    }

    // ---- 2026-11-07 (shift 6) process-engineering additions ------------

    // Resolves a body to the display id used in reports: _bodies reverse map,
    // falling back to the JournalIdentifier (same convention as list output).
    private static string BodyIdOf(Body b)
    {
        foreach (var kv in _bodies)
        {
            if (kv.Value != null && kv.Value.Tag == b.Tag) return kv.Key;
        }
        string jid = "";
        try { jid = b.JournalIdentifier; } catch { }
        return (jid.Length > 0) ? jid : ("BODY_TAG_" + b.Tag.ToString());
    }

    // Strict body resolver for explicit id lists (no fallback-to-first-solid:
    // an unknown id must be an error, not a silently wrong analysis target).
    private static Body StrictResolveBody(string id)
    {
        Body b;
        if (!string.IsNullOrEmpty(id) && _bodies.TryGetValue(id, out b)) return b;
        Body[] all = _part.Bodies.ToArray();
        foreach (Body x in all)
        {
            string jid = "";
            try { jid = x.JournalIdentifier; } catch { }
            if (jid == id) return x;
        }
        throw new Exception("unknown body_id: " + id + " (see nx_list_bodies)");
    }

    // Collects LEAF components (no children) of an assembly for interference
    // pairs. GetChildren is defensive (broken components degrade to a skip) -
    // same convention as nx_list_assembly.
    private static void CollectLeafComponents(NXOpen.Assemblies.Component parent,
        List<DisplayableObject> acc, List<string> ids)
    {
        if (parent == null) return;
        NXOpen.Assemblies.Component[] kids = null;
        try { kids = parent.GetChildren(); } catch { kids = null; }
        if (kids == null || kids.Length == 0) return;
        foreach (NXOpen.Assemblies.Component c in kids)
        {
            if (c == null) continue;
            NXOpen.Assemblies.Component[] grand = null;
            try { grand = c.GetChildren(); } catch { grand = null; }
            if (grand != null && grand.Length > 0) { CollectLeafComponents(c, acc, ids); continue; }
            acc.Add(c);
            string nm = "";
            try { nm = c.Name; } catch { }
            if (string.IsNullOrEmpty(nm)) { try { nm = c.JournalIdentifier; } catch { } }
            ids.Add(nm);
        }
    }

    // nx_set_feature_suppressed <feature> <0|1>
    // Suppress (1) or unsuppress (0) a feature -> intermediate operation models
    // (suppress the features added by LATER operations to get the OP-state
    // solid). <feature> is a 1-based index into the _part.Features order
    // nx_list_features reports, or a feature name / JournalIdentifier (exact
    // match first, then unique case-insensitive substring; ambiguous names are
    // rejected with the match count). Idempotent: suppressing an already
    // suppressed feature is a no-op success. Echoes before/after state and the
    // total suppressed count (count-verification, project standard).
    private static string SetFeatureSuppressed(string[] parts)
    {
        if (_part == null) return ErrJson("no active part");
        if (parts.Length < 3)
            return ErrJson("usage: nx_set_feature_suppressed <feature> <0|1>");
        string want = parts[1];
        int mode;
        if (!int.TryParse(parts[2], out mode) || (mode != 0 && mode != 1))
            return ErrJson("usage: nx_set_feature_suppressed <feature> <0|1> (1=suppress 0=unsuppress)");
        NXOpen.Features.Feature[] all = _part.Features.ToArray();
        if (all.Length == 0) return ErrJson("no features in work part");
        NXOpen.Features.Feature target = null;
        int index = 0, hits = 0;
        int asInt;
        if (int.TryParse(want, out asInt))
        {
            if (asInt < 1 || asInt > all.Length)
                return ErrJson("feature index out of range 1.." + all.Length +
                    " (nx_list_features order)");
            target = all[asInt - 1];
            index = asInt;
            hits = 1;
        }
        else
        {
            for (int i = 0; i < all.Length; i++)
            {
                string jid = "", nm = "";
                try { jid = all[i].JournalIdentifier; } catch { }
                try { nm = all[i].GetFeatureName(); } catch { }
                bool exact = (jid == want) || (nm == want);
                bool sub = !exact &&
                    ((jid.Length > 0 && jid.IndexOf(want, StringComparison.OrdinalIgnoreCase) >= 0) ||
                     (nm.Length > 0 && nm.IndexOf(want, StringComparison.OrdinalIgnoreCase) >= 0));
                if (exact) { target = all[i]; index = i + 1; hits = 1; break; }
                if (sub) { hits++; if (target == null) { target = all[i]; index = i + 1; } }
            }
            if (target == null)
                return ErrJson("feature not found: " + want + " (see nx_list_features)");
            if (hits > 1)
                return ErrJson("ambiguous feature name '" + want + "' matches " + hits +
                    " features; pass the 1-based index from nx_list_features instead");
        }
        bool before = false;
        try { before = target.Suppressed; } catch { }
        string fname = "";
        try { fname = target.GetFeatureName(); } catch { }
        try
        {
            if (mode == 1) { if (!before) target.Suppress(); }
            else { if (before) target.Unsuppress(); }
        }
        catch (Exception ex)
        {
            return ErrJson("feature " + (mode == 1 ? "suppress" : "unsuppress") +
                " failed: " + ex.Message);
        }
        bool after = before;
        try { after = target.Suppressed; } catch { }
        // Silent no-op guard (project standard: "Commit 成功但没产出" is the
        // classic NX trap): Suppress() may neither throw nor change state on
        // features that do not support suppression (probed 2026-11-07: datum
        // csys 基准坐标系 stays 0 -> 0). Turn that into an explicit error.
        if (mode == 1 && !before && !after)
            return ErrJson("suppress had no effect on feature '" + fname +
                "' (may not support suppression); state unchanged");
        if (mode == 0 && before && after)
            return ErrJson("unsuppress had no effect on feature '" + fname +
                "' (parent/dependency may keep it suppressed); state unchanged");
        int suppressedCount = 0;
        foreach (NXOpen.Features.Feature f in all)
        {
            try { if (f.Suppressed) suppressedCount++; } catch { }
        }
        string res = "feature[" + index + "] '" + fname + "' suppressed " +
            (before ? "1" : "0") + " -> " + (after ? "1" : "0") +
            "; suppressed total " + suppressedCount + "/" + all.Length;
        return "{\"ok\":true,\"feature_index\":" + index +
            ",\"feature_name\":\"" + Esc(fname) + "\"" +
            ",\"suppressed_before\":" + (before ? "true" : "false") +
            ",\"suppressed_after\":" + (after ? "true" : "false") +
            ",\"suppressed_count\":" + suppressedCount +
            ",\"result\":\"" + Esc(res) + "\"}";
    }

    // nx_delete_feature <feature_spec> [cascade=1]  (2026-11-18 shift 40) —
    // delete ONE feature from the work part (the AI self-repair loop: a wrong
    // slot/chamfer must not need an nx_undo that rolls back unrelated work,
    // and suppress only hides the geometry). Addressing mirrors
    // nx_set_feature_suppressed: an int is the 1-based nx_list_features
    // index; otherwise the feature JournalIdentifier / localized name
    // (exact first, then unique case-insensitive substring, ambiguous ->
    // explicit error). Deletion goes through the house route proven by
    // nx_delete_annotation (Session.UpdateManager.AddObjectsToDeleteList -
    // AddToDeleteList is deprecated in NX12.0.0 - + DoUpdate on a visible
    // undo mark).
    // LIVE FINDING (shift 40): a headless UpdateManager delete CASCADES
    // through dependent features silently (the GUI asks "delete
    // dependents?", the pipe route takes the default) - deleting the base
    // extrude wiped every dependent boolean and the whole body. The default
    // therefore REFUSES a feature that reports children (GetChildren) and
    // names them; cascade=1 opts in, and the response echoes the actual
    // before/after counts so a multi-feature cascade is visible.
    // Verified by counting - a "successful" update that left the feature in
    // the tree is the classic NX trap and is an explicit error, never a
    // silent success.
    private static string DeleteFeatureCmd(string[] parts)
    {
        if (_part == null) return ErrJson("no active part");
        if (parts.Length < 2)
            return ErrJson("usage: nx_delete_feature <feature_spec> [cascade=1] "
                + "(1-based nx_list_features index | feature name/JournalIdentifier)");
        if (_session == null) _session = Session.GetSession();
        string want = parts[1].Trim();
        bool cascade = (parts.Length >= 3 && parts[2].Trim() == "cascade=1");
        NXOpen.Features.Feature[] all = _part.Features.ToArray();
        if (all.Length == 0) return ErrJson("no features in work part");
        NXOpen.Features.Feature target = null;
        int index = 0, hits = 0;
        int asInt;
        if (int.TryParse(want, out asInt))
        {
            if (asInt < 1 || asInt > all.Length)
                return ErrJson("feature index out of range 1.." + all.Length +
                    " (nx_list_features order)");
            target = all[asInt - 1];
            index = asInt;
        }
        else
        {
            for (int i = 0; i < all.Length; i++)
            {
                string jid = "", nm = "";
                try { jid = all[i].JournalIdentifier; } catch { }
                try { nm = all[i].GetFeatureName(); } catch { }
                bool exact = (jid == want) || (nm == want);
                bool sub = !exact &&
                    ((jid.Length > 0 && jid.IndexOf(want, StringComparison.OrdinalIgnoreCase) >= 0) ||
                     (nm.Length > 0 && nm.IndexOf(want, StringComparison.OrdinalIgnoreCase) >= 0));
                if (exact) { target = all[i]; index = i + 1; hits = 1; break; }
                if (sub) { hits++; if (target == null) { target = all[i]; index = i + 1; } }
            }
            if (target == null)
                return ErrJson("feature not found: " + want + " (see nx_list_features)");
            if (hits > 1)
                return ErrJson("ambiguous feature name '" + want + "' matches " + hits +
                    " features; pass the 1-based index from nx_list_features instead");
        }
        string fname = "";
        try { fname = target.GetFeatureName(); } catch { }
        string fjid = "";
        try { fjid = target.JournalIdentifier; } catch { }
        // Dependent-feature guard (live findings above): NX's headless delete
        // cascades through dependent features without the GUI confirmation,
        // and feature-tree GetChildren() does NOT carry the body-ownership
        // chain (probe shift 40: base extrude reports children=[] and an
        // empty reverse scan until a subtract lands on its body; the
        // subtract's GetParents() then names the base extrude). The reliable
        // direction is the REVERSE SCAN: any feature that lists the target
        // among ITS GetParents() is a dependent and would be cascaded away.
        var dependents = new List<string>();
        foreach (NXOpen.Features.Feature f in all)
        {
            if (f.Tag == target.Tag) continue;
            try
            {
                foreach (NXOpen.Features.Feature p in f.GetParents())
                {
                    if (p.Tag == target.Tag)
                    {
                        string dn = "";
                        try { dn = f.GetFeatureName(); } catch { }
                        dependents.Add(string.IsNullOrEmpty(dn) ? "?" : dn);
                        break;
                    }
                }
            }
            catch { }
        }
        if (!cascade && dependents.Count > 0)
        {
            return ErrJson("feature '" + fname + "' has " + dependents.Count +
                " dependent feature(s): " + string.Join(", ", dependents) +
                " - deleting it would cascade-remove them and their geometry;"
                + " delete the children first, pass cascade=1 to accept the"
                + " cascade, or suppress it with nx_set_feature_suppressed");
        }
        int beforeCount = all.Length;
        NXOpen.Session.UndoMarkId mark =
            _session.SetUndoMark(NXOpen.Session.MarkVisibility.Visible, "MCP Delete Feature");
        try
        {
            _session.UpdateManager.AddObjectsToDeleteList(
                new NXOpen.TaggedObject[] { target });
            _session.UpdateManager.DoUpdate(mark);
        }
        catch (Exception ex)
        {
            return ErrJson("delete feature '" + fname + "' failed: " + ex.Message +
                " (NX refused the update; the feature may be referenced by"
                + " another one - delete the children first, or suppress it"
                + " with nx_set_feature_suppressed)");
        }
        int afterCount = 0;
        try { afterCount = _part.Features.ToArray().Length; } catch { }
        if (afterCount >= beforeCount)
            return ErrJson("delete feature '" + fname + "' did not take: feature count "
                + beforeCount + " -> " + afterCount + " (update failed or was refused)");
        int removed = beforeCount - afterCount;
        string res = "feature[" + index + "] '" + fname + "' deleted; features "
            + beforeCount + " -> " + afterCount
            + (removed > 1 ? (" (cascade removed " + removed + ")") : "");
        return "{\"ok\":true,\"feature_index\":" + index +
            ",\"feature_name\":\"" + Esc(fname) + "\"" +
            ",\"feature_jid\":\"" + Esc(fjid) + "\"" +
            ",\"features_before\":" + beforeCount +
            ",\"features_after\":" + afterCount +
            ",\"cascade\":" + (removed > 1 ? "true" : "false") +
            ",\"result\":\"" + Esc(res) + "\"}";
    }

    // nx_probe_feat_children <feature_spec>  (2026-11-18 shift 40, retained
    // unexposed) — dependency-graph probe: echoes GetParents()/GetChildren()
    // names both ways for one feature, plus the reverse scan (which other
    // features list this one in THEIR GetParents()). Purpose: pin which
    // direction actually carries the body-ownership chain that makes the
    // headless delete cascade (the GUI asks, the pipe does not). Feeds the
    // nx_delete_feature dependent-feature guard.
    private static string QJoin(List<string> xs)
    {
        var sb2 = new StringBuilder();
        for (int i = 0; i < xs.Count; i++)
        {
            if (i > 0) sb2.Append(',');
            sb2.Append('"').Append(Esc(xs[i])).Append('"');
        }
        return sb2.ToString();
    }

    private static string ProbeFeatChildren(string[] parts)
    {
        if (_part == null) return ErrJson("no active part");
        if (parts.Length < 2)
            return ErrJson("usage: nx_probe_feat_children <feature_spec>");
        string want = parts[1].Trim();
        NXOpen.Features.Feature[] all = _part.Features.ToArray();
        NXOpen.Features.Feature target = null;
        int asInt;
        if (int.TryParse(want, out asInt) && asInt >= 1 && asInt <= all.Length)
            target = all[asInt - 1];
        else
        {
            for (int i = 0; i < all.Length; i++)
            {
                string nm = "";
                try { nm = all[i].GetFeatureName(); } catch { }
                if (nm == want || nm.IndexOf(want, StringComparison.OrdinalIgnoreCase) >= 0)
                { target = all[i]; break; }
            }
        }
        if (target == null) return ErrJson("feature not found: " + want);
        string fname = "";
        try { fname = target.GetFeatureName(); } catch { }
        var parents = new List<string>();
        try
        {
            foreach (NXOpen.Features.Feature p in target.GetParents())
            {
                string n = "";
                try { n = p.GetFeatureName(); } catch { }
                parents.Add(string.IsNullOrEmpty(n) ? "?" : n);
            }
        }
        catch (Exception e) { parents.Add("<GetParents threw: " + e.Message + ">"); }
        var children = new List<string>();
        try
        {
            foreach (NXOpen.Features.Feature c in target.GetChildren())
            {
                string n = "";
                try { n = c.GetFeatureName(); } catch { }
                children.Add(string.IsNullOrEmpty(n) ? "?" : n);
            }
        }
        catch (Exception e) { children.Add("<GetChildren threw: " + e.Message + ">"); }
        // reverse scan: features that list the target among their parents
        var reverse = new List<string>();
        foreach (NXOpen.Features.Feature f in all)
        {
            if (f.Tag == target.Tag) continue;
            try
            {
                foreach (NXOpen.Features.Feature p in f.GetParents())
                {
                    if (p.Tag == target.Tag)
                    {
                        string n = "";
                        try { n = f.GetFeatureName(); } catch { }
                        reverse.Add(string.IsNullOrEmpty(n) ? "?" : n);
                        break;
                    }
                }
            }
            catch { }
        }
        var sb = new StringBuilder();
        sb.Append("{\"ok\":true,\"feature_name\":\"").Append(Esc(fname)).Append('"')
          .Append(",\"parents\":[").Append(QJoin(parents)).Append(']')
          .Append(",\"children\":[").Append(QJoin(children)).Append(']')
          .Append(",\"reverse_parents\":[").Append(QJoin(reverse)).Append(']')
          .Append(",\"total\":").Append(all.Length).Append('}');
        return sb.ToString();
    }

    // nx_check_interference [asm=1] [c1=<ids>] [c2=<ids>] [zone=<mm>] [keep_set=1]
    // Assembly interference / clearance check via NXOpen.Assemblies
    // .ClearanceAnalysisBuilder (the Analysis > Assembly Clearance feature).
    // Bodies mode (default): pairs among the work part's solid bodies (0-face
    // consumed bodies skipped, same defense as nx_list_holes), or the explicit
    // c1=/c2= BODY id subsets (c2 given -> cross-set pairs only, e.g. workpiece
    // vs fixture). asm=1: pairs among the LEAF components of the work part
    // assembly. zone=<mm> additionally reports clearance violations (< zone) as
    // SOFT hits; 0 (default) reports only HARD/TOUCH/containment. Pair
    // read-back iterates the pairs WE submitted (GetNextInterference has no
    // documented first-pair entry; nx_count echoes GetNumberOfInterferences so
    // a mismatch is visible). The clearance set is deleted after read-back
    // unless keep_set=1 (query tools must not leave state behind). Items look
    // like "HARD BODY_1 BODY_2 depth=12.5" / "TOUCH COMP_A COMP_B".
    private static string CheckInterference(string[] parts)
    {
        if (_part == null) return ErrJson("no active part");
        bool asmMode = false, keepSet = false;
        double zone = 0.0;
        string c1spec = "", c2spec = "";
        for (int i = 1; i < parts.Length; i++)
        {
            string p = parts[i];
            if (p.StartsWith("asm=", StringComparison.Ordinal)) asmMode = (D(p.Substring(4)) != 0.0);
            else if (p.StartsWith("zone=", StringComparison.Ordinal)) zone = D(p.Substring(5));
            else if (p.StartsWith("c1=", StringComparison.Ordinal)) c1spec = p.Substring(3);
            else if (p.StartsWith("c2=", StringComparison.Ordinal)) c2spec = p.Substring(3);
            else if (p.StartsWith("keep_set=", StringComparison.Ordinal)) keepSet = (D(p.Substring(9)) != 0.0);
            else return ErrJson("unknown option: " + p + " (asm= c1= c2= zone= keep_set=)");
        }
        List<DisplayableObject> setA = new List<DisplayableObject>();
        List<string> idsA = new List<string>();
        List<DisplayableObject> setB = new List<DisplayableObject>();
        List<string> idsB = new List<string>();
        string mode = asmMode ? "components" : "bodies";
        int loadNotes = 0;
        try
        {
            if (asmMode)
            {
                CollectLeafComponents(_part.ComponentAssembly.RootComponent, setA, idsA);
                // NX reopens assemblies with children structure-only; an exact
                // clearance analysis on unloaded bodies silently finds NOTHING
                // (probed 2026-11-07: fresh assembly reports the overlap HARD,
                // the saved+reopened one reported 0). Pull every leaf
                // component's geometry in first - same managed prototype
                // LoadFully route as nx_add_component / OpenPart.
                for (int i = 0; i < setA.Count; i++)
                {
                    var c = setA[i] as NXOpen.Assemblies.Component;
                    if (c == null) continue;
                    try
                    {
                        NXOpen.BasePart cp = c.Prototype as NXOpen.BasePart;
                        if (cp != null)
                        {
                            NXOpen.PartLoadStatus pls = cp.LoadFully();
                            if (pls != null) { try { pls.Dispose(); } catch { } }
                            loadNotes++;
                        }
                    }
                    catch (Exception el) { Log("interference load warn: " + el.Message); }
                }
            }
            else if (c1spec.Length > 0 || c2spec.Length > 0)
            {
                if (c1spec.Length > 0)
                    foreach (string id in c1spec.Split(','))
                        if (id.Length > 0)
                        {
                            Body b = StrictResolveBody(id);
                            setA.Add(b); idsA.Add(BodyIdOf(b));
                        }
            }
            else
            {
                foreach (Body b in _part.Bodies.ToArray())
                {
                    if (!b.IsSolidBody) continue;
                    try { if (b.GetFaces().Length == 0) continue; } catch { continue; }
                    setA.Add(b);
                    idsA.Add(BodyIdOf(b));
                }
            }
            if (c2spec.Length > 0)
            {
                if (asmMode)
                    return ErrJson("c2= applies to bodies mode only (asm=1 checks leaf components)");
                foreach (string id in c2spec.Split(','))
                    if (id.Length > 0)
                    {
                        Body b = StrictResolveBody(id);
                        setB.Add(b); idsB.Add(BodyIdOf(b));
                    }
            }
        }
        catch (Exception ex)
        {
            return ErrJson("interference collection failed: " + ex.Message);
        }
        // explicit c2-only usage: the c2 list becomes the within-set collection
        if (setA.Count == 0 && setB.Count > 0)
        {
            setA = setB; idsA = idsB;
            setB = new List<DisplayableObject>(); idsB = new List<string>();
        }
        int totalObjs = setA.Count + setB.Count;
        if (totalObjs < 2)
            return ErrJson("need at least 2 objects for interference check (got " + totalObjs + ")");
        if (totalObjs > 60)
            return ErrJson("too many objects (" + totalObjs +
                "); use c1=/c2= subsets (limit 60)");
        _session = Session.GetSession();
        NXOpen.Assemblies.ClearanceSet set = null;
        var items = new List<string>();
        int pairsChecked = 0, nxCount = -1;
        try
        {
            var bld = _part.AssemblyManager.CreateClearanceAnalysisBuilder(null);
            try
            {
                bld.ClearanceBetween = asmMode
                    ? NXOpen.Assemblies.ClearanceAnalysisBuilder.ClearanceBetweenEntity.Components
                    : NXOpen.Assemblies.ClearanceAnalysisBuilder.ClearanceBetweenEntity.Bodies;
                bld.CalculationMethod =
                    NXOpen.Assemblies.ClearanceAnalysisBuilder.CalculationMethodType.Exact;
                bld.IsCalculatePenetrationDepth = true;
                bld.SaveInterferenceGeometry = false;
                if (!asmMode) bld.IsIgnorePairsWithinSamePart = false;
                if (zone > 0.0)
                    bld.SetDefaultClearanceZone(bld.CreateClearanceZoneExpression(F(zone)));
                foreach (DisplayableObject o in setA) bld.CollectionOneObjects.Add(o);
                foreach (DisplayableObject o in setB) bld.CollectionTwoObjects.Add(o);
                set = bld.Commit() as NXOpen.Assemblies.ClearanceSet;
                if (set == null)
                    return ErrJson("clearance analysis Commit did not return a ClearanceSet");
            }
            finally { try { bld.Destroy(); } catch { } }
            try
            {
                set.PerformAnalysis(NXOpen.Assemblies.ClearanceSet.ReanalyzeOutOfDateExcludedPairs.True);
            }
            catch (Exception pe) { Log("perform_analysis warn: " + pe.Message); }
            try { nxCount = set.GetNumberOfInterferences(); } catch { }
            // pair read-back over the pairs we submitted
            List<DisplayableObject> other = setB;
            List<string> otherIds = idsB;
            for (int i = 0; i < setA.Count; i++)
            {
                int jStart;
                if (setB.Count > 0) { other = setB; otherIds = idsB; jStart = 0; }
                else { other = setA; otherIds = idsA; jStart = i + 1; }
                for (int j = jStart; j < other.Count; j++)
                {
                    pairsChecked++;
                    NXOpen.Assemblies.ClearanceSet.InterferenceType it =
                        NXOpen.Assemblies.ClearanceSet.InterferenceType.NoInterference;
                    bool flag1 = false;
                    NXOpen.DisplayableObject[] geo = null;
                    Point3d p1 = new Point3d(), p2 = new Point3d();
                    string info = "";
                    int i1 = 0, i2 = 0, i3 = 0;
                    double depth = 0.0;
                    Vector3d v1 = new Vector3d();
                    Point3d p3 = new Point3d(), p4 = new Point3d();
                    try
                    {
                        set.GetInterferenceData(setA[i], other[j], out it, out flag1,
                            out geo, out p1, out p2, out info, out i1, out i2, out i3,
                            out depth, out v1, out p3, out p4);
                    }
                    catch (Exception ge)
                    {
                        Log("get_interference_data warn: " + ge.Message);
                        continue;
                    }
                    if (it == NXOpen.Assemblies.ClearanceSet.InterferenceType.NoInterference)
                        continue;
                    string line = it.ToString().ToUpperInvariant() + " " + idsA[i] + " " + otherIds[j];
                    if (it == NXOpen.Assemblies.ClearanceSet.InterferenceType.Soft)
                        line += " clearance<" + F(zone);
                    else if (it == NXOpen.Assemblies.ClearanceSet.InterferenceType.Hard)
                        line += " depth=" + F(depth);
                    items.Add(line);
                }
            }
        }
        catch (Exception ex)
        {
            return ErrJson("check_interference failed: " + ex.Message);
        }
        // leave the part clean: delete the analysis set unless explicitly kept
        bool setDeleted = false;
        string setMsg = "";
        if (set != null && !keepSet)
        {
            try { set.Delete(); setDeleted = true; }
            catch (Exception de) { setMsg = "set_delete failed: " + de.Message; }
        }
        else if (set != null)
        {
            try { setMsg = "set kept: " + set.Name; } catch { }
        }
        var sb = new System.Text.StringBuilder();
        sb.Append("{\"ok\":true,\"mode\":\"").Append(mode).Append("\"");
        sb.Append(",\"objects\":").Append(totalObjs);
        sb.Append(",\"pairs_checked\":").Append(pairsChecked);
        sb.Append(",\"loaded_children\":").Append(loadNotes);
        sb.Append(",\"count\":").Append(items.Count);
        sb.Append(",\"nx_count\":").Append(nxCount);
        sb.Append(",\"set_deleted\":").Append(setDeleted ? "true" : "false");
        sb.Append(",\"set_msg\":\"").Append(Esc(setMsg)).Append("\"");
        sb.Append(",\"items\":[");
        for (int i = 0; i < items.Count; i++)
        {
            if (i > 0) sb.Append(",");
            sb.Append("\"").Append(Esc(items[i])).Append("\"");
        }
        sb.Append("]");
        string res = (items.Count == 0)
            ? ("no interference in " + pairsChecked + " pair(s), " + totalObjs + " object(s)")
            : (items.Count + " interference pair(s) of " + pairsChecked + " checked");
        if (nxCount > items.Count)
            res += "; NX reports " + nxCount + " hit(s) but pair read-back found " +
                items.Count + " - rerun with keep_set=1 to inspect the set";
        sb.Append(",\"result\":\"").Append(Esc(res)).Append("\"}");
        return sb.ToString();
    }

    // nx_save_part_as <path> - Save As (intermediate operation states from one
    // master model: OP10 blank / OP20 semi-finished / finished). The work part
    // switches to the new file (same as interactive File > Save As); loader
    // active-part tracking follows the new FullPath. Same CGM modal-prompt
    // guard as nx_save_part.
    private static string SavePartAs(string[] parts)
    {
        if (_part == null) return ErrJson("no active part");
        if (parts.Length < 2) return ErrJson("usage: nx_save_part_as <path>");
        string path = parts[1];
        try { _part.SaveOptions.DrawingCgmData = false; }
        catch (Exception e) { Log("save options warn: " + e.Message); }
        NXOpen.PartSaveStatus st = null;
        try
        {
            st = _part.SaveAs(path);
            _partPath = _part.FullPath;
            int unsaved = 0;
            try { unsaved = st.NumberUnsavedParts; } catch { }
            return OkJson("saved_as", _part.FullPath, "saved as " + _part.FullPath +
                " unsaved_parts=" + unsaved);
        }
        catch (Exception ex)
        {
            return ErrJson("save_as failed: " + ex.Message);
        }
        finally { if (st != null) { try { st.Dispose(); } catch { } } }
    }

    private static string Undo()
    {
        if (_session == null) _session = Session.GetSession();
        try
        {
            _session.UndoToLastVisibleMark();
            return OkJson("undone to last visible mark");
        }
        catch
        {
            // no visible undo mark (e.g. right after startup): no-op success,
            // matching the Python bridge behaviour of reporting no change
            return OkJson("nothing to undo");
        }
    }

    // ---- assembly constraints (装配约束) --------------------------------
    // 2026-11-11 第十五班. API route reflection-probed off NXOpen.dll (NX12):
    //   ComponentAssembly.Positioner      -> NXOpen.Positioning.ComponentPositioner
    //   positioner.BeginAssemblyConstraints() / EndAssemblyConstraints()
    //   positioner.CreateConstraint()     -> Constraint   (method on the BASE
    //                                      Positioner class - a DeclaringType
    //                                      filter misses it, see TODO交接)
    //   constraint.ConstraintType         = Constraint.Type.Touch/Distance/...
    //   constraint.CreateConstraintReference(movable, geometry, usesAxis,
    //                                        isIndirect)
    //   positioner.Constraints            -> ConstraintCollection (listing)
    // NOTE (enum names): NX12 .NET has NO TouchAlign member - the GUI's
    // "touch align" maps to Type.Touch here. GetConstraintStatus() ->
    // SolverStatus.Solved is the read-back gate; anything else is an error
    // and the failed constraint is deleted again so the session stays clean.
    // geometry is PROTOTYPE geometry (component.Prototype part faces / work
    // part datums) per the 14th shift's reflection reading; live test pins it.

    private static readonly Dictionary<string, string> _constraintTypes =
        new Dictionary<string, string>
        {
            { "touch", "Touch" },
            { "concentric", "Concentric" },
            { "fix", "Fix" },
            { "distance", "Distance" },
            { "parallel", "Parallel" },
            { "perpendicular", "Perpendicular" },
            { "center12", "Center12" },
            { "center22", "Center22" },
            { "angle", "Angle" },
            { "fit", "Fit" },
            { "orient_angle", "OrientAngle" },
            { "bond", "Bond" },
        };

    // Flat prototype-face enumeration: solid bodies of the part in Bodies
    // order, faces in body.GetFaces() order. Shared by nx_list_component_faces
    // and the COMP:f<i> constraint references so the f<i> index space is the
    // same for both (the nx_list_faces convention).
    private static Face[] CollectProtoFaces(NXOpen.BasePart proto)
    {
        var acc = new List<Face>();
        NXOpen.Part p = proto as NXOpen.Part;
        if (p == null) return acc.ToArray();
        foreach (Body b in p.Bodies.ToArray())
        {
            if (!b.IsSolidBody) continue;
            Face[] fs = null;
            try { fs = b.GetFaces(); } catch { continue; }
            if (fs == null) continue;
            foreach (Face f in fs) acc.Add(f);
        }
        return acc.ToArray();
    }

    // Occurrence wrapper of a prototype object under a component instance:
    // UF_ASSEM_find_occurrence(component.Tag, protoObj.Tag) -> occurrence
    // tag, NXObjectManager.Get wraps it back into the .NET object. Returns
    // null when the lookup fails (caller falls back to the prototype object).
    private static NXObject OccurrenceObject(NXOpen.Assemblies.Component comp,
        NXObject protoObj)
    {
        try
        {
            NXOpen.UF.UFSession uf = NXOpen.UF.UFSession.GetUFSession();
            Tag occT = uf.Assem.FindOccurrence(comp.Tag, protoObj.Tag);
            if (occT == Tag.Null) return null;
            return (NXObject)NXOpen.Utilities.NXObjectManager.Get(occT);
        }
        catch { return null; }
    }

    private static Face OccurrenceFace(NXOpen.Assemblies.Component comp, Face protoFace)
    {
        return OccurrenceObject(comp, protoFace) as Face;
    }

    // Flat prototype-edge enumeration: solid bodies of the part in Bodies
    // order, edges in body.GetEdges() order (nx_list_edges convention, and
    // the index space of nx_list_component_edges / <component>:e<i> refs).
    private static Edge[] CollectProtoEdges(NXOpen.BasePart proto)
    {
        var acc = new List<Edge>();
        NXOpen.Part p = proto as NXOpen.Part;
        if (p == null) return acc.ToArray();
        foreach (Body b in p.Bodies.ToArray())
        {
            if (!b.IsSolidBody) continue;
            Edge[] es = null;
            try { es = b.GetEdges(); } catch { continue; }
            if (es == null) continue;
            foreach (Edge e in es) acc.Add(e);
        }
        return acc.ToArray();
    }

    // One constraint reference spec -> (movable object, geometry, usesAxis).
    // Spec syntax:
    //   <component>:f<i>   face i of the component's PROTOTYPE part (index
    //                      space of nx_list_component_faces)
    //   <component>:e<i>   edge i of the component's PROTOTYPE part (index
    //                      space of nx_list_component_edges) - concentric
    //                      between circular edges is the GUI-equivalent
    //                      route (face->face concentric CannotSolve even
    //                      with two analytic type-16 walls, live-probed)
    //   <component>        the component itself (fix-style reference)
    //   BODY_<n>:f<i>      face i of a registered work part body
    //   BODY_<n>:e<i>      edge i of a registered work part body
    //                      (nx_list_edges index space)
    //   PLANE_<n>          registered datum plane (work part)
    //   AXIS_<n>           registered datum axis (work part)
    // movable = the owning component (child component / root component for
    // work part geometry) - the convention GUI journals record.
    private static string ResolveConstraintRef(string spec,
        out NXObject movable, out NXObject geometry, out bool usesAxis,
        out string label)
    {
        movable = null; geometry = null; usesAxis = true; label = spec;
        if (_part == null) return "no active part";
        spec = spec.Trim();

        if (spec.StartsWith("PLANE_", StringComparison.OrdinalIgnoreCase)
            || spec.StartsWith("AXIS_", StringComparison.OrdinalIgnoreCase))
        {
            string key = spec.ToUpperInvariant();
            NXObject datum = null;
            if (spec.StartsWith("PLANE_"))
            {
                DatumPlane dp;
                if (_planes.TryGetValue(key, out dp)) datum = dp;
            }
            else
            {
                DatumAxis da;
                if (_axes.TryGetValue(key, out da)) datum = da;
            }
            if (datum == null)
                return "unknown datum " + spec
                    + " (create it with nx_create_datum_plane / nx_create_datum_axis"
                    + " in this session first)";
            geometry = datum;
            NXOpen.Assemblies.Component root = null;
            try { root = _part.ComponentAssembly.RootComponent; } catch { }
            movable = (NXObject)root ?? (NXObject)datum;
            return null;
        }

        int ci = spec.LastIndexOf(':');
        if (ci < 0)
        {
            // bare component: fix-style reference (movable = geometry = comp)
            NXOpen.Assemblies.Component compB;
            string merr = ResolveComponent(spec, out compB);
            if (merr != null) return merr;
            movable = compB;
            geometry = compB;
            usesAxis = false;
            return null;
        }

        string owner = spec.Substring(0, ci).Trim();
        string idxPart = spec.Substring(ci + 1).Trim();
        char kind = idxPart.Length > 0
            ? char.ToLowerInvariant(idxPart[0]) : ' ';
        int fi;
        if ((kind != 'f' && kind != 'e')
            || !int.TryParse(idxPart.Substring(1), out fi) || fi < 0)
            return "spec must be <owner>:f<index> or <owner>:e<index>: " + spec;
        bool wantFace = (kind == 'f');

        NXObject mov;
        NXObject protoObj = null;
        NXOpen.Assemblies.Component comp = null;
        if (owner.StartsWith("BODY_", StringComparison.OrdinalIgnoreCase))
        {
            Body b;
            try { b = ResolveBodyStrict(owner, "constraint reference"); }
            catch (Exception e) { return e.Message; }
            int n;
            try { n = wantFace ? b.GetFaces().Length : b.GetEdges().Length; }
            catch (Exception e)
            { return "body " + owner + " has no geometry: " + e.Message; }
            if (fi >= n)
                return (wantFace ? "face" : "edge") + " index " + fi
                    + " out of range 0.." + (n - 1) + " for " + owner
                    + " (" + n + " " + (wantFace ? "faces" : "edges") + ","
                    + " see nx_list_faces / nx_list_edges)";
            try
            {
                protoObj = wantFace ? (NXObject)b.GetFaces()[fi]
                                    : (NXObject)b.GetEdges()[fi];
            }
            catch (Exception e) { return "body geometry read failed: " + e.Message; }
            NXOpen.Assemblies.Component root = null;
            try { root = _part.ComponentAssembly.RootComponent; } catch { }
            mov = (NXObject)root ?? (NXObject)b;
        }
        else
        {
            string merr = ResolveComponent(owner, out comp);
            if (merr != null) return merr;
            NXOpen.BasePart proto;
            try { proto = comp.Prototype as NXOpen.BasePart; }
            catch (Exception e) { return "component " + owner + " prototype unavailable: " + e.Message; }
            if (proto == null)
                return "component " + owner + " part is not loaded in session"
                    + " (constraint geometry needs the prototype part)";
            int n;
            if (wantFace) n = CollectProtoFaces(proto).Length;
            else n = CollectProtoEdges(proto).Length;
            if (fi >= n)
                return (wantFace ? "face" : "edge") + " index " + fi
                    + " out of range 0.." + (n - 1) + " for " + owner
                    + " (" + n + " " + (wantFace ? "faces" : "edges") + ","
                    + " see nx_list_component_faces / nx_list_component_edges)";
            try
            {
                protoObj = wantFace
                    ? (NXObject)CollectProtoFaces(proto)[fi]
                    : (NXObject)CollectProtoEdges(proto)[fi];
            }
            catch (Exception e) { return "prototype geometry read failed: " + e.Message; }
            mov = comp;
        }
        // GUI journals reference the OCCURRENCE object under the component,
        // not the bare prototype object - with a prototype face the solver
        // cannot tie the geometry to the movable component and reports
        // BetweenFixed. UF_ASSEM_find_occurrence maps prototype -> the
        // occurrence for THIS component instance (the
        // component.FindObject("PROTO#...") journal-handle route does NOT
        // resolve programmatically - probed 2026-11-11); fall back to the
        // prototype object only if the occurrence lookup fails.
        NXObject occObj = (owner.StartsWith("BODY_",
            StringComparison.OrdinalIgnoreCase))
            ? null : OccurrenceObject(comp, protoObj);
        geometry = occObj ?? protoObj;
        movable = mov;
        return null;
    }

    // Delete a positioning constraint: NX12 .NET has NO NXObject.Delete -
    // deletion goes through the UpdateManager delete list (GUI journal route:
    // SetUndoMark -> AddToDeleteList -> DoUpdate). Returns null on success.
    private static string DeleteConstraintViaUpdate(NXOpen.Positioning.Constraint c)
    {
        try
        {
            var m = _session.SetUndoMark(
                Session.MarkVisibility.Invisible, "nx_mcp delete constraint");
            _session.UpdateManager.AddToDeleteList(c);
            int errs = _session.UpdateManager.DoUpdate(m);
            if (errs != 0) return "DoUpdate reported " + errs + " error(s)";
            return null;
        }
        catch (Exception e) { return e.Message; }
    }

    // nx_create_constraint <type> <ref1> [ref2] [offset=V] [angle=V] [save=1]
    // type: touch|concentric|fix|distance|parallel|perpendicular|center12|
    //       center22|angle|fit|orient_angle|bond
    // fix takes ONE reference (bare component). Everything else takes two.
    // offset= is the Distance value (mm, SetExpression); angle= the Angle
    // value (degrees). After EndAssemblyConstraints the solver status is
    // read back - anything but Solved is an error and the constraint is
    // deleted again. Echoes per-component origins before/after so the AI
    // sees whether (and where) the movable component was pulled.
    private static string CreateConstraint(string[] parts)
    {
        if (parts.Length < 3)
            return ErrJson("usage: nx_create_constraint <type> <ref1> [ref2]"
                + " [offset=V] [angle=V] [save=1]");
        try
        {
            _session = Session.GetSession();
            if (_part == null) return ErrJson("no active part; run nx_create_part first");

            string typeTok = parts[1].Trim().ToLowerInvariant();
            string enumName;
            if (!_constraintTypes.TryGetValue(typeTok, out enumName))
                return ErrJson("unknown constraint type: " + typeTok
                    + " (known: " + string.Join(", ",
                        new List<string>(_constraintTypes.Keys).ToArray()) + ")");

            bool save = false;
            double offset = 0.0, angle = 0.0;
            bool haveOffset = false, haveAngle = false;
            List<string> refs = new List<string>();
            for (int i = 2; i < parts.Length; i++)
            {
                string p = parts[i];
                if (p.StartsWith("offset=", StringComparison.OrdinalIgnoreCase))
                {
                    if (!double.TryParse(p.Substring(7), NumberStyles.Float,
                            CultureInfo.InvariantCulture, out offset))
                        return ErrJson("offset is not a number: " + p.Substring(7));
                    haveOffset = true;
                }
                else if (p.StartsWith("angle=", StringComparison.OrdinalIgnoreCase))
                {
                    if (!double.TryParse(p.Substring(6), NumberStyles.Float,
                            CultureInfo.InvariantCulture, out angle))
                        return ErrJson("angle is not a number: " + p.Substring(6));
                    haveAngle = true;
                }
                else if (p.StartsWith("save=", StringComparison.OrdinalIgnoreCase))
                {
                    save = p.Substring(5).Trim() == "1";
                }
                else
                {
                    refs.Add(p);
                }
            }
            int needRefs = (typeTok == "fix") ? 1 : 2;
            if (refs.Count != needRefs)
                return ErrJson("constraint type " + typeTok + " needs " + needRefs
                    + " reference(s), got " + refs.Count
                    + " (fix: bare component; others: ref1 ref2)");

            NXOpen.Positioning.ComponentPositioner pos =
                _part.ComponentAssembly.Positioner;
            if (pos == null) return ErrJson("part has no assembly positioner");
            try
            {
                NXOpen.Assemblies.Arrangement act =
                    _part.ComponentAssembly.ActiveArrangement;
                if (act != null) pos.PrimaryArrangement = act;
            }
            catch { }

            // resolve all references BEFORE opening the constraint block
            NXObject[] movables = new NXObject[refs.Count];
            NXObject[] geoms = new NXObject[refs.Count];
            bool[] axes = new bool[refs.Count];
            string lblTmp;
            for (int i = 0; i < refs.Count; i++)
            {
                string merr = ResolveConstraintRef(refs[i],
                    out movables[i], out geoms[i], out axes[i], out lblTmp);
                if (merr != null) return ErrJson("reference " + (i + 1) + ": " + merr);
            }

            // capture component origins before the solve
            var originsBefore = new List<string>();
            var seenComps = new List<NXOpen.Assemblies.Component>();
            foreach (NXObject mv in movables)
            {
                NXOpen.Assemblies.Component mc = mv as NXOpen.Assemblies.Component;
                if (mc == null || seenComps.Contains(mc)) continue;
                seenComps.Add(mc);
                Point3d po; Matrix3x3 mo;
                try { mc.GetPosition(out po, out mo); } catch { continue; }
                originsBefore.Add("{\"component\":\""
                    + Esc(ComponentName(mc)) + "\",\"origin\":["
                    + V3(po.X) + "," + V3(po.Y) + "," + V3(po.Z) + "]}");
            }

            var mark = _session.SetUndoMark(
                Session.MarkVisibility.Invisible, "nx_mcp constraint");
            NXOpen.Positioning.Constraint c = null;
            try
            {
                pos.BeginAssemblyConstraints();
                c = pos.CreateConstraint();
                if (c == null) return ErrJson("CreateConstraint returned null");
                c.ConstraintType = (NXOpen.Positioning.Constraint.Type)
                    Enum.Parse(typeof(NXOpen.Positioning.Constraint.Type), enumName);
                for (int i = 0; i < refs.Count; i++)
                {
                    c.CreateConstraintReference(movables[i], geoms[i],
                        axes[i], false);
                }
                if (typeTok == "fix")
                {
                    try { c.GetReferences()[0].SetFixHint(true); }
                    catch (Exception e) { Log("fix hint warn: " + e.Message); }
                }
                if (haveOffset && typeTok == "distance")
                    c.SetExpression(F(offset));
                if (haveAngle && (typeTok == "angle" || typeTok == "orient_angle"))
                    c.SetExpression(F(angle));
                pos.EndAssemblyConstraints();
            }
            catch (Exception ce)
            {
                // roll the failed constraint back out - a dangling unsolved
                // constraint would poison every later solve
                if (c != null) DeleteConstraintViaUpdate(c);
                try { pos.EndAssemblyConstraints(); } catch { }
                try { _session.UpdateManager.DoUpdate(mark); } catch { }
                return ErrJson("create constraint failed: " + ce.Message);
            }
            int updErrs = 0;
            try { updErrs = _session.UpdateManager.DoUpdate(mark); }
            catch (Exception eu) { Log("constraint update warn: " + eu.Message); }
            if (updErrs != 0) Log("constraint update warn: " + updErrs + " failed object(s)");

            // read-back: references + solver status must be Solved
            NXOpen.Positioning.ConstraintReference[] rbRefs = c.GetReferences();
            NXOpen.Positioning.Constraint.SolverStatus st =
                c.GetConstraintStatus();
            string stName = st.ToString();
            if (st != NXOpen.Positioning.Constraint.SolverStatus.Solved)
            {
                DeleteConstraintViaUpdate(c);
                return ErrJson("constraint did not solve (status " + stName
                    + ") - deleted again; check references/offset");
            }

            string jid = "";
            try { jid = c.JournalIdentifier ?? ""; } catch { }
            var refsSb = new StringBuilder();
            for (int i = 0; i < rbRefs.Length; i++)
            {
                if (i > 0) refsSb.Append(",");
                NXObject mv = null, ge = null;
                try { mv = rbRefs[i].GetMovableObject(); } catch { }
                try { ge = rbRefs[i].GetGeometry(); } catch { }
                refsSb.Append("{\"movable\":\"")
                    .Append(Esc(NxObjLabel(mv))).Append("\",\"geometry\":\"")
                    .Append(Esc(NxObjLabel(ge))).Append("\"}");
            }

            var originsAfter = new List<string>();
            foreach (NXOpen.Assemblies.Component mc in seenComps)
            {
                Point3d po; Matrix3x3 mo;
                try { mc.GetPosition(out po, out mo); } catch { continue; }
                originsAfter.Add("{\"component\":\""
                    + Esc(ComponentName(mc)) + "\",\"origin\":["
                    + V3(po.X) + "," + V3(po.Y) + "," + V3(po.Z) + "]}");
            }

            bool saved = false;
            if (save)
            {
                _part.Save(NXOpen.BasePart.SaveComponents.@True,
                           NXOpen.BasePart.CloseAfterSave.@False);
                saved = true;
            }
            return "{\"ok\":true,\"constraint\":\"" + Esc(jid) + "\""
                + ",\"type\":\"" + Esc(typeTok) + "\""
                + ",\"status\":\"" + Esc(stName) + "\""
                + ",\"references\":[" + refsSb.ToString() + "]"
                + ",\"origins_before\":[" + string.Join(",", originsBefore.ToArray()) + "]"
                + ",\"origins_after\":[" + string.Join(",", originsAfter.ToArray()) + "]"
                + ",\"saved\":" + (saved ? "true" : "false")
                + ",\"message\":\"constraint " + typeTok + " solved ("
                + rbRefs.Length + " references)"
                + (haveOffset ? " offset=" + F(offset) : "")
                + (haveAngle ? " angle=" + F(angle) : "")
                + (saved ? " (part saved)" : "") + "\"}";
        }
        catch (Exception e)
        {
            return ErrJson("create_constraint failed: " + e.Message);
        }
    }

    private static string ComponentName(NXOpen.Assemblies.Component c)
    {
        try { if (!string.IsNullOrEmpty(c.Name)) return c.Name; } catch { }
        try { return c.DisplayName ?? ""; } catch { }
        return "";
    }

    // short label of an NXObject for constraint read-backs: component name,
    // face "type@tag", datum registry-style name
    private static string NxObjLabel(NXObject o)
    {
        if (o == null) return "";
        NXOpen.Assemblies.Component oc = o as NXOpen.Assemblies.Component;
        if (oc != null) return ComponentName(oc);
        try
        {
            string nm = o.Name;
            if (!string.IsNullOrEmpty(nm)) return nm;
        }
        catch { }
        Face f = o as Face;
        if (f != null)
        {
            string t = "";
            try { t = f.SolidFaceType.ToString(); } catch { }
            return "face(" + t + ")@" + f.Tag;
        }
        return o.GetType().Name + "@" + o.Tag;
    }

    // nx_list_constraints - all constraints of the work part positioner.
    // index c<i> (this session's listing order) + JournalIdentifier address
    // nx_delete_constraint.
    private static string ListConstraints(string[] parts)
    {
        try
        {
            _session = Session.GetSession();
            if (_part == null) return ErrJson("no active part; run nx_create_part first");
            NXOpen.Positioning.ComponentPositioner pos =
                _part.ComponentAssembly.Positioner;
            if (pos == null) return ErrJson("part has no assembly positioner");
            NXOpen.Positioning.Constraint[] cons = pos.Constraints.ToArray();
            var sb = new StringBuilder();
            sb.Append("{\"ok\":true,\"count\":").Append(cons.Length)
              .Append(",\"constraints\":[");
            for (int i = 0; i < cons.Length; i++)
            {
                if (i > 0) sb.Append(",");
                NXOpen.Positioning.Constraint c = cons[i];
                string jid = "", tname = "", stName = "";
                try { jid = c.JournalIdentifier ?? ""; } catch { }
                try { tname = c.ConstraintType.ToString(); } catch { }
                try { stName = c.GetConstraintStatus().ToString(); } catch { }
                string expr = "";
                try { expr = c.OffsetRightHandSide ?? ""; } catch { }
                if (expr.Length == 0)
                {
                    // distance/angle values set via SetExpression land on
                    // Expression (OffsetRightHandSide stays empty on NX12)
                    try
                    {
                        NXOpen.Expression ex = c.Expression;
                        if (ex != null) expr = ex.RightHandSide ?? "";
                    }
                    catch { }
                }
                sb.Append("{\"index\":\"c").Append(i).Append("\"")
                  .Append(",\"jid\":\"").Append(Esc(jid)).Append("\"")
                  .Append(",\"type\":\"").Append(Esc(tname)).Append("\"")
                  .Append(",\"status\":\"").Append(Esc(stName)).Append("\"");
                if (expr.Length > 0)
                {
                    // the right-hand side can be a literal ("12") or a part
                    // expression name ("P5") - only emit a number when it parses
                    double offVal;
                    if (double.TryParse(expr, NumberStyles.Float,
                            CultureInfo.InvariantCulture, out offVal))
                        sb.Append(",\"offset\":").Append(F(offVal));
                    else
                        sb.Append(",\"offset_expr\":\"").Append(Esc(expr)).Append("\"");
                }
                sb.Append(",\"references\":[");
                NXOpen.Positioning.ConstraintReference[] rr = null;
                try { rr = c.GetReferences(); } catch { }
                if (rr != null)
                {
                    for (int k = 0; k < rr.Length; k++)
                    {
                        if (k > 0) sb.Append(",");
                        NXObject mv = null, ge = null;
                        try { mv = rr[k].GetMovableObject(); } catch { }
                        try { ge = rr[k].GetGeometry(); } catch { }
                        sb.Append("{\"movable\":\"").Append(Esc(NxObjLabel(mv)))
                          .Append("\",\"geometry\":\"").Append(Esc(NxObjLabel(ge)))
                          .Append("\"}");
                    }
                }
                sb.Append("]}");
            }
            sb.Append("]}");
            return sb.ToString();
        }
        catch (Exception e)
        {
            return ErrJson("list_constraints failed: " + e.Message);
        }
    }

    // nx_delete_constraint <c<i>|journal_id> [save=1]
    // Journal identifiers can contain spaces ("HANDLE O-34"), so trailing
    // tokens are re-joined (save= is the only option token).
    private static string DeleteConstraintCmd(string[] parts)
    {
        if (parts.Length < 2)
            return ErrJson("usage: nx_delete_constraint <c<i>|journal_id> [save=1]");
        try
        {
            _session = Session.GetSession();
            if (_part == null) return ErrJson("no active part; run nx_create_part first");
            var wantSb = new StringBuilder();
            bool save = false;
            for (int i = 1; i < parts.Length; i++)
            {
                string p = parts[i];
                if (p.StartsWith("save=", StringComparison.OrdinalIgnoreCase))
                {
                    save = p.Substring(5).Trim() == "1";
                }
                else
                {
                    if (wantSb.Length > 0) wantSb.Append(" ");
                    wantSb.Append(p);
                }
            }
            string want = wantSb.ToString().Trim();
            if (want.Length == 0)
                return ErrJson("usage: nx_delete_constraint <c<i>|journal_id> [save=1]");

            NXOpen.Positioning.ComponentPositioner pos =
                _part.ComponentAssembly.Positioner;
            if (pos == null) return ErrJson("part has no assembly positioner");
            NXOpen.Positioning.Constraint[] cons = pos.Constraints.ToArray();
            NXOpen.Positioning.Constraint target = null;
            string how = "";
            int idx;
            if (want.StartsWith("c", StringComparison.OrdinalIgnoreCase)
                && int.TryParse(want.Substring(1), out idx))
            {
                if (idx < 0 || idx >= cons.Length)
                    return ErrJson("constraint index out of range 0.."
                        + (cons.Length - 1) + " (nx_list_constraints order)");
                target = cons[idx];
                how = "index " + want;
            }
            else
            {
                foreach (NXOpen.Positioning.Constraint c in cons)
                {
                    string jid = "";
                    try { jid = c.JournalIdentifier ?? ""; } catch { }
                    if (jid == want) { target = c; how = "jid " + want; break; }
                }
                if (target == null)
                    return ErrJson("unknown constraint: " + want
                        + " (see nx_list_constraints)");
            }
            string delJid = "";
            try { delJid = target.JournalIdentifier ?? ""; } catch { }

            string delErr = DeleteConstraintViaUpdate(target);
            if (delErr != null)
                return ErrJson("delete constraint failed: " + delErr);

            // read-back: the constraint must be gone from the collection
            int remaining = 0;
            bool stillThere = false;
            try
            {
                NXOpen.Positioning.Constraint[] now = pos.Constraints.ToArray();
                remaining = now.Length;
                foreach (NXOpen.Positioning.Constraint c in now)
                {
                    string jid = "";
                    try { jid = c.JournalIdentifier ?? ""; } catch { }
                    if (jid == delJid && delJid.Length > 0) { stillThere = true; break; }
                }
            }
            catch { }
            if (stillThere)
                return ErrJson("constraint " + delJid + " still present after delete");

            if (save)
            {
                _part.Save(NXOpen.BasePart.SaveComponents.@True,
                           NXOpen.BasePart.CloseAfterSave.@False);
            }
            return OkJson("deleted " + how + " (" + delJid + "), " + remaining
                + " constraint(s) remain" + (save ? " (part saved)" : ""));
        }
        catch (Exception e)
        {
            return ErrJson("delete_constraint failed: " + e.Message);
        }
    }

    // nx_list_component_edges <component>
    // Lists the edges of a component's PROTOTYPE part (flat over solid
    // bodies, body order = Bodies collection). The e<i> index here is the
    // SAME index space nx_create_constraint's <component>:e<i> references
    // use. Per edge: solid edge type (Linear/Circle/...), both vertices,
    // length; circular edges additionally report arc center + radius via
    // UF_CURVE.AskArcData (null when NX refuses - identification still
    // works via vertices/type/length). Read-only.
    private static string ListComponentEdges(string[] parts)
    {
        if (parts.Length < 2)
            return ErrJson("usage: nx_list_component_edges <component>");
        try
        {
            _session = Session.GetSession();
            if (_part == null) return ErrJson("no active part; run nx_create_part first");
            NXOpen.Assemblies.Component comp;
            string merr = ResolveComponent(parts[1].Trim(), out comp);
            if (merr != null) return ErrJson(merr);
            NXOpen.BasePart proto;
            try { proto = comp.Prototype as NXOpen.BasePart; }
            catch (Exception e) { return ErrJson("component prototype unavailable: " + e.Message); }
            if (proto == null)
                return ErrJson("component " + parts[1].Trim()
                    + " part is not loaded in session");
            Edge[] edges = CollectProtoEdges(proto);
            NXOpen.UF.UFSession ufL = NXOpen.UF.UFSession.GetUFSession();
            var sb = new StringBuilder();
            sb.Append("{\"ok\":true,\"component\":\"")
              .Append(Esc(ComponentName(comp))).Append("\"")
              .Append(",\"part\":\"").Append(Esc(proto.FullPath ?? "")).Append("\"")
              .Append(",\"edge_count\":").Append(edges.Length)
              .Append(",\"address_syntax\":\"")
              .Append(Esc(ComponentName(comp))).Append(":e<i>\"")
              .Append(",\"edges\":[");
            for (int i = 0; i < edges.Length; i++)
            {
                Edge e = edges[i];
                if (i > 0) sb.Append(",");
                string etype = "Other";
                try { etype = e.SolidEdgeType.ToString(); } catch { }
                Point3d v1 = new Point3d(), v2 = new Point3d();
                try { e.GetVertices(out v1, out v2); } catch { }
                double len = 0.0;
                try { len = e.GetLength(); } catch { }
                string arcStr = "null";
                if (etype == "Circle")
                {
                    try
                    {
                        NXOpen.UF.UFCurve.Arc arc;
                        ufL.Curve.AskArcData(e.Tag, out arc);
                        arcStr = "{\"center\":[" + F(arc.arc_center[0]) + ","
                            + F(arc.arc_center[1]) + "," + F(arc.arc_center[2]) + "]"
                            + ",\"radius\":" + F(arc.radius) + "}";
                    }
                    catch { arcStr = "null"; }
                }
                sb.Append("{\"index\":").Append(i)
                  .Append(",\"edge_type\":\"").Append(etype).Append("\"")
                  .Append(",\"v1\":[").Append(F(v1.X)).Append(",").Append(F(v1.Y))
                  .Append(",").Append(F(v1.Z)).Append("]")
                  .Append(",\"v2\":[").Append(F(v2.X)).Append(",").Append(F(v2.Y))
                  .Append(",").Append(F(v2.Z)).Append("]")
                  .Append(",\"length\":").Append(F(len))
                  .Append(",\"arc\":").Append(arcStr)
                  .Append("}");
            }
            sb.Append("]}");
            return sb.ToString();
        }
        catch (Exception e)
        {
            return ErrJson("list_component_edges failed: " + e.Message);
        }
    }

    // nx_list_component_faces <component>
    // Lists the faces of a component's PROTOTYPE part (flat over solid bodies,
    // body order = Bodies collection). The f<i> index here is the SAME index
    // space nx_create_constraint's <component>:f<i> references use. Per face:
    // solid face type + UF type + param-span-center point/normal (the
    // ListHoles sampling route - AskFaceData reads zeros for this project's
    // swept walls) + edge count. Read-only.
    private static string ListComponentFaces(string[] parts)
    {
        if (parts.Length < 2)
            return ErrJson("usage: nx_list_component_faces <component>");
        try
        {
            _session = Session.GetSession();
            if (_part == null) return ErrJson("no active part; run nx_create_part first");
            NXOpen.Assemblies.Component comp;
            string merr = ResolveComponent(parts[1].Trim(), out comp);
            if (merr != null) return ErrJson(merr);
            NXOpen.BasePart proto;
            try { proto = comp.Prototype as NXOpen.BasePart; }
            catch (Exception e) { return ErrJson("component prototype unavailable: " + e.Message); }
            if (proto == null)
                return ErrJson("component " + parts[1].Trim()
                    + " part is not loaded in session (nx_add_component loads fully,"
                    + " manually opened assemblies need nx_open_part on the child)");
            Face[] faces = CollectProtoFaces(proto);
            NXOpen.UF.UFSession ufL = NXOpen.UF.UFSession.GetUFSession();
            var sb = new StringBuilder();
            sb.Append("{\"ok\":true,\"component\":\"")
              .Append(Esc(ComponentName(comp))).Append("\"")
              .Append(",\"part\":\"").Append(Esc(proto.FullPath ?? "")).Append("\"")
              .Append(",\"face_count\":").Append(faces.Length)
              .Append(",\"address_syntax\":\"")
              .Append(Esc(ComponentName(comp))).Append(":f<i>\"")
              .Append(",\"faces\":[");
            for (int i = 0; i < faces.Length; i++)
            {
                Face fc = faces[i];
                if (i > 0) sb.Append(",");
                string ftype = "Other";
                try { ftype = fc.SolidFaceType.ToString(); } catch { }
                string tagStr = "0";
                try { tagStr = fc.Tag.ToString(); } catch { }
                // occurrence diagnostics: constraint references need the
                // occurrence face (see ResolveConstraintRef) - surface
                // whether the UF lookup resolved for this face
                string pjid = "";
                try { pjid = fc.JournalIdentifier ?? ""; } catch { }
                bool occOk = false;
                string occTag = "0";
                try
                {
                    Face occ = OccurrenceFace(comp, fc);
                    if (occ != null) { occOk = true; occTag = occ.Tag.ToString(); }
                }
                catch { occOk = false; }
                int ufType = 0;
                try
                {
                    double[] fPoint = new double[3];
                    double[] fDir = new double[3];
                    double[] fBox = new double[6];
                    double fRad = 0.0, fRadData = 0.0;
                    int fNorm = 0;
                    ufL.Modl.AskFaceData(fc.Tag, out ufType, fPoint, fDir, fBox,
                        out fRad, out fRadData, out fNorm);
                }
                catch { }
                string ptStr = "null", dirStr = "null";
                try
                {
                    double[] mm = new double[4];
                    ufL.Modl.AskFaceUvMinmax(fc.Tag, mm);
                    double u0 = mm[0], umax = mm[1], v0 = mm[2], vmax = mm[3];
                    if (umax > u0 && vmax > v0)
                    {
                        double[] cpt = new double[3];
                        double[] cnm = new double[3];
                        double[] crr = new double[2];
                        if (FacePropsAt(ufL, fc.Tag,
                            u0 + 0.5 * (umax - u0), v0 + 0.5 * (vmax - v0),
                            cpt, cnm, crr))
                        {
                            ptStr = "[" + F(cpt[0]) + "," + F(cpt[1]) + ","
                                + F(cpt[2]) + "]";
                            dirStr = "[" + F(cnm[0]) + "," + F(cnm[1]) + ","
                                + F(cnm[2]) + "]";
                        }
                    }
                }
                catch { }
                int nAdj = 0;
                try { Edge[] ed = fc.GetEdges(); nAdj = (ed != null) ? ed.Length : 0; }
                catch { }
                sb.Append("{\"index\":").Append(i)
                  .Append(",\"tag\":").Append(tagStr)
                  .Append(",\"face_type\":\"").Append(ftype).Append("\"")
                  .Append(",\"uf_type\":").Append(ufType)
                  .Append(",\"jid\":\"").Append(Esc(pjid)).Append("\"")
                  .Append(",\"occ_resolved\":").Append(occOk ? "true" : "false")
                  .Append(",\"occ_tag\":\"").Append(occTag).Append("\"")
                  .Append(",\"point\":").Append(ptStr)
                  .Append(",\"dir\":").Append(dirStr)
                  .Append(",\"adjacent_edges\":").Append(nAdj)
                  .Append("}");
            }
            sb.Append("]}");
            return sb.ToString();
        }
        catch (Exception e)
        {
            return ErrJson("list_component_faces failed: " + e.Message);
        }
    }
}
