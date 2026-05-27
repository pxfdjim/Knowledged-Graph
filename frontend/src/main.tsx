import React, { useEffect, useMemo, useRef, useState } from "react";
import { createRoot } from "react-dom/client";
import cytoscape from "cytoscape";
import * as echarts from "echarts/core";
import { EffectScatterChart, LinesChart, ScatterChart } from "echarts/charts";
import { GeoComponent, TooltipComponent } from "echarts/components";
import { CanvasRenderer } from "echarts/renderers";
import {
  AlertTriangle,
  CircleDot,
  DatabaseZap,
  FileQuestion,
  GitBranch,
  Layers3,
  LayoutDashboard,
  LoaderCircle,
  Network,
  Search,
  SlidersHorizontal,
  Trophy,
  Waypoints,
  Zap
} from "lucide-react";
import chinaGeoJson from "./assets/china-100000-full.json";
import "./styles.css";

echarts.use([GeoComponent, TooltipComponent, LinesChart, ScatterChart, EffectScatterChart, CanvasRenderer]);

const API_BASE =
  import.meta.env.VITE_API_BASE ?? `${window.location.protocol}//${window.location.hostname}:8003/api`;

type Page = "overview" | "explore" | "explicit" | "answers" | "communities" | "powertopology";

type GeoPosition = [number, number];
type GeoRing = GeoPosition[];
type GeoPolygon = GeoRing[];
type ChinaGeoFeature = {
  properties?: { name?: string; adcode?: number | string; level?: string };
  geometry?: {
    type?: string;
    coordinates?: unknown;
  };
};
type ChinaGeoCollection = { features?: ChinaGeoFeature[] };

const CHINA_GEO = chinaGeoJson as ChinaGeoCollection;
let chinaMapRegistered = false;

type Overview = {
  node_count: number;
  edge_count: number;
  entity_types: Record<string, number>;
  relation_types: Record<string, number>;
  community_levels: Record<string, { community_count: number; assigned_node_count: number }>;
  qa_example_count: number;
};

type Entity = {
  id: string;
  label: string;
  types: string[];
  degree: number;
  properties: Record<string, string>;
};

type GraphEdge = {
  source: string;
  target: string;
  relation: string;
};

type PathResult = {
  found: boolean;
  reason?: string;
  path: GraphEdge[];
};

type Subgraph = {
  root: string;
  found: boolean;
  nodes: Entity[];
  edges: GraphEdge[];
};

type QaExample = {
  id: number;
  source_file: string;
  line: number;
  question: string;
  result: string;
  reasoning_chains: unknown[];
};

type ReasoningStep = [string, string, string];
type ReasoningChain = ReasoningStep[];

type QaAnswer = {
  matched: boolean;
  exact?: boolean;
  score?: number;
  reason?: string;
  item?: QaExample;
};

type CommunitySummary = {
  community_id: string;
  node_count: number;
  theme: string;
  basis: string;
  dominant_types: Record<string, number>;
  representative_nodes: string[];
  sample_nodes: { id: string; type: string }[];
};

type CommunityDetail = {
  level: string;
  community_id: string;
  node_count: number;
  theme: string;
  basis: string;
  dominant_types: Record<string, number>;
  representative_nodes: string[];
  nodes: { id: string; type: string }[];
};

type Communities = {
  level: string;
  total: number;
  communities: CommunitySummary[];
};

type GraphDataset = {
  id: string;
  label: string;
  node_count: number;
  edge_count: number;
};

type ExplicitDataset = {
  dataset: string;
  algorithm: string;
  node_count: number;
  edge_count: number;
  top_node: string | null;
  top_node_score: number;
  source_type: string;
  ranking_types: string[];
  type_counts: Record<string, number>;
};

type ExplicitRankingItem = {
  rank: number;
  entity_id: string;
  name: string;
  type: string;
  score: number;
  metrics: {
    matrix_pgtspr: number;
    projection_prior: number;
    teleport_prior: number;
    degree: number;
    in_degree: number;
    out_degree: number;
  };
};

type ExplicitRankings = {
  dataset: string;
  ranking: string;
  items: ExplicitRankingItem[];
  total_available: number;
};

type PtOverview = {
  node_count: number;
  edge_count: number;
  type_counts: Record<string, number>;
  province_count: number;
  community_count: number;
  importance_node_count: number;
  plant_evidence_count: number;
  quality: {
    components?: number;
    largest_component_size?: number;
    node_types?: Record<string, number>;
    edge_types?: Record<string, number>;
    low_confidence_ratio?: number;
  };
};

type PtImportanceItem = {
  rank: number;
  node_id: string;
  name: string;
  type: string;
  lon: number;
  lat: number;
  voltage_kv: number;
  province: string;
  city: string;
  district: string;
  degree: number;
  community_id: string;
  importance_score: number;
  final_importance_score: number;
  topology_core_score: number;
  boundary_gateway_score: number;
  voltage_hub_score: number;
  source_access_score: number;
  betweenness_score: number;
  participation_coefficient: number;
  pagerank: number;
  weighted_degree: number;
};

type PtImportanceResult = {
  total_available: number;
  returned: number;
  sort_by: string;
  items: PtImportanceItem[];
};

type PtCommunitySummary = {
  community_id: string;
  node_count: number;
  type_counts: Record<string, number>;
  province_count: number;
  provinces: string[];
  top_node: string;
  top_importance: number;
};

type PtCommunityList = {
  total: number;
  communities: PtCommunitySummary[];
};

type PtNode = {
  id: string;
  name: string;
  label?: string;
  type: string;
  voltage_kv: number;
  province: string;
  city: string;
  district?: string;
  degree: number;
  community_id?: string;
  final_importance_score?: number;
  importance_score?: number;
  importance?: Partial<PtImportanceItem>;
};

type PtCommunityDetail = {
  community_id: string;
  node_count: number;
  type_counts: Record<string, number>;
  nodes: PtNode[];
};

type PtSubgraph = {
  root: string;
  found: boolean;
  nodes: PtNode[];
  edges: GraphEdge[];
};

type PtGeoNode = PtNode & {
  lon: number;
  lat: number;
  final_importance_score: number;
  importance_score: number;
};

type PtGeoEdge = {
  source: string;
  target: string;
  relation: string;
  source_lon: number;
  source_lat: number;
  target_lon: number;
  target_lat: number;
};

type PtGeoMapResult = {
  bounds: { min_lon: number; max_lon: number; min_lat: number; max_lat: number };
  nodes: PtGeoNode[];
  edges: PtGeoEdge[];
};

function apiUrl(path: string, params?: Record<string, string | number | undefined>) {
  const url = new URL(`${API_BASE}${path}`);
  for (const [key, value] of Object.entries(params ?? {})) {
    if (value !== undefined) url.searchParams.set(key, String(value));
  }
  return url.toString();
}

async function getJson<T>(path: string, params?: Record<string, string | number | undefined>): Promise<T> {
  const response = await fetch(apiUrl(path, params));
  if (!response.ok) throw new Error(`${response.status} ${response.statusText}`);
  return response.json() as Promise<T>;
}

function useAsync<T>(loader: () => Promise<T>, deps: React.DependencyList) {
  const [data, setData] = useState<T | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    let alive = true;
    setLoading(true);
    setError(null);
    loader()
      .then((value) => {
        if (alive) setData(value);
      })
      .catch((err: unknown) => {
        if (alive) setError(err instanceof Error ? err.message : String(err));
      })
      .finally(() => {
        if (alive) setLoading(false);
      });
    return () => {
      alive = false;
    };
  }, deps);

  return { data, error, loading };
}

function entityTone(entity: Entity | undefined) {
  const type = entity?.types?.[0] ?? "unknown";
  return nodeTone(type);
}

function toneLabel(tone: string) {
  const labels: Record<string, string> = {
    person: "人物",
    org: "组织",
    event: "事件",
    topic: "主题",
    email: "邮件",
    location: "地点",
    default: "其他"
  };
  return labels[tone] ?? tone;
}

function toneColor(tone: string) {
  const colors: Record<string, string> = {
    person: "#c2415d",
    org: "#2563a8",
    event: "#b7791f",
    topic: "#7057c8",
    email: "#168276",
    location: "#2f7d9a",
    default: "#718093"
  };
  return colors[tone] ?? colors.default;
}

function nodeTone(type: string) {
  const normalized = type.toLowerCase();
  if (normalized.includes("person")) return "person";
  if (normalized.includes("organization")) return "org";
  if (normalized.includes("event")) return "event";
  if (normalized.includes("topic")) return "topic";
  if (normalized.includes("email")) return "email";
  if (normalized.includes("location")) return "location";
  return "default";
}

function entityTypeLabel(type: string) {
  const normalized = type.toLowerCase();
  const labels: Record<string, string> = {
    person: "人物",
    organization: "组织",
    org: "组织",
    event: "事件",
    topic: "主题",
    email: "邮件",
    thread: "线程",
    time: "时间",
    task: "任务",
    location: "地点",
    unknown: "未知"
  };
  return labels[normalized] ?? type;
}

function propertyLabel(key: string) {
  const normalized = key.toLowerCase();
  const labels: Record<string, string> = {
    id: "编号",
    entity_id: "实体编号",
    entityid: "实体编号",
    node_id: "节点编号",
    community_id: "关系群组",
    source_file: "来源文件",
    line: "行号",
    question: "问题",
    result: "答案",
    score: "得分",
    rank: "排名",
    dataset: "数据集",
    algorithm: "算法",
    source_type: "来源类型",
    name: "名称",
    type: "类型",
    matrix_pgtspr: "矩阵投影评分",
    projection_prior: "投影先验",
    type_prior: "类型先验",
    teleport_prior: "跳转先验",
    weighted_out_degree: "加权出度",
    weighted_degree: "加权度数",
    pagerank: "节点排名值",
    degree: "连接度",
    in_degree: "入度",
    out_degree: "出度",
    Name: "名称",
    Email_Address: "邮箱",
    Job_Title: "职务",
    Industry: "行业",
    Org_Type: "组织类型",
    Parent_Org: "上级组织",
    Region: "区域",
    Keywords: "关键词",
    Category: "类别",
    Description: "描述",
    Status: "状态",
    Priority: "优先级",
    Task_Type: "任务类型",
    Sensitivity_Level: "敏感级别",
    Trend: "趋势",
    Peak_Time: "高峰时间"
  };
  return labels[normalized] ?? labels[key] ?? key.replaceAll("_", " ");
}

function propertyValueLabel(key: string, value: string) {
  if (key.toLowerCase() === "type") return entityTypeLabel(value);
  return value;
}

function rankingLabel(key: string) {
  const labels: Record<string, string> = {
    matrix_pgtspr_top: "综合排名",
    projection_prior_top: "投影先验",
    teleport_prior_top: "跳转先验"
  };
  return labels[key] ?? key;
}

function formatScore(value: number) {
  if (!Number.isFinite(value)) return "0";
  return value >= 0.01 ? value.toFixed(4) : value.toExponential(2);
}

function compactText(value: string, length = 34) {
  return value.length > length ? `${value.slice(0, length - 1)}…` : value;
}

function isScalar(value: unknown) {
  return value === null || ["string", "number", "boolean"].includes(typeof value);
}

function normalizeReasoningStep(value: unknown): ReasoningStep | null {
  if (!Array.isArray(value) || value.length < 3) return null;
  const [source, relation, target] = value;
  if (!isScalar(source) || !isScalar(relation) || !isScalar(target)) return null;
  return [String(source), String(relation), String(target)];
}

function collectReasoningSteps(value: unknown): ReasoningStep[] {
  const direct = normalizeReasoningStep(value);
  if (direct) return [direct];
  if (!Array.isArray(value)) return [];
  return value.flatMap((item) => collectReasoningSteps(item));
}

function normalizeReasoningChains(value: unknown): ReasoningChain[] {
  if (!Array.isArray(value)) return [];
  return value
    .map((item) => collectReasoningSteps(item))
    .filter((chain) => chain.length > 0);
}

function ptNodeTypeLabel(t: string) {
  const l: Record<string, string> = { substation: "变电站", power_plant: "电厂", switching_station: "开关站", line_endpoint: "线路端点" };
  return l[t] ?? t;
}
function ptNodeTypeColor(t: string) {
  const c: Record<string, string> = { substation: "#2563a8", power_plant: "#d97706", switching_station: "#7057c8", line_endpoint: "#718093" };
  return c[t] ?? "#718093";
}
function ptVoltageColor(kv: string | number) {
  const v = typeof kv === "string" ? parseFloat(kv) : kv;
  if (!Number.isFinite(v) || v === 0) return "#718093";
  if (v >= 1000) return "#dc2626"; if (v >= 500) return "#d97706"; if (v >= 220) return "#2563a8"; if (v >= 110) return "#0e9384"; return "#718093";
}

function ptNodeFromImportance(item: PtImportanceItem): PtNode {
  return {
    id: item.node_id,
    name: item.name,
    type: item.type,
    voltage_kv: item.voltage_kv,
    province: item.province,
    city: item.city,
    district: item.district,
    degree: item.degree,
    community_id: item.community_id,
    final_importance_score: item.final_importance_score,
    importance_score: item.importance_score
  };
}

function ptNodeMatchesFilters(node: PtNode | null, filters: { query: string; nodeType: string; province: string; minVoltage: number }) {
  if (!node) return false;
  const query = filters.query.trim().toLowerCase();
  const province = filters.province.trim();
  if (filters.nodeType && node.type.toLowerCase() !== filters.nodeType.toLowerCase()) return false;
  if (province && !node.province.includes(province)) return false;
  if (filters.minVoltage && (node.voltage_kv || 0) < filters.minVoltage) return false;
  if (query && !node.id.toLowerCase().includes(query) && !node.name.toLowerCase().includes(query)) return false;
  return true;
}

function normalizeProvinceName(value: string | undefined) {
  return (value ?? "")
    .replace(/壮族自治区|回族自治区|维吾尔自治区|自治区|特别行政区|省|市/g, "")
    .trim();
}

function provinceFeatureForName(province: string | undefined) {
  const normalized = normalizeProvinceName(province);
  if (!normalized) return null;
  return (CHINA_GEO.features ?? []).find((feature) => normalizeProvinceName(feature.properties?.name) === normalized) ?? null;
}

function SectionTitle({ eyebrow, title }: { eyebrow: string; title: string }) {
  return (
    <div className="sectionTitle">
      <h1>{title}</h1>
    </div>
  );
}

function Metric({ label, value }: { label: string; value: number }) {
  return (
    <div className="metric">
      <span>{label}</span>
      <strong>{value.toLocaleString()}</strong>
    </div>
  );
}

function LoadingBlock({ label = "正在读取数据" }: { label?: string }) {
  return (
    <div className="quietBlock">
      <LoaderCircle className="spin" size={18} />
      <span>{label}</span>
    </div>
  );
}

function ErrorBlock({ message }: { message: string }) {
  return (
    <div className="errorBlock">
      <AlertTriangle size={18} />
      <span>{message}</span>
    </div>
  );
}

function highlightCytoscapeNeighborhood(cy: cytoscape.Core, nodeId: string | null) {
  cy.elements().removeClass("faded highlighted selected");
  if (!nodeId) return;
  const node = cy.getElementById(nodeId);
  if (!node.length) return;
  const neighborhood = node.closedNeighborhood();
  cy.elements().not(neighborhood).addClass("faded");
  neighborhood.addClass("highlighted");
  node.addClass("selected");
}

function EvidenceMap({
  graph,
  selectedId,
  onSelect
}: {
  graph: Subgraph | null;
  selectedId: string | null;
  onSelect: (entity: Entity) => void;
}) {
  const containerRef = useRef<HTMLDivElement | null>(null);
  const cyRef = useRef<cytoscape.Core | null>(null);
  const nodesById = useMemo(() => new Map((graph?.nodes ?? []).map((node) => [node.id, node])), [graph]);
  const typeCounts = useMemo(() => {
    return (graph?.nodes ?? []).reduce<Record<string, number>>((acc, node) => {
      const tone = entityTone(node);
      acc[tone] = (acc[tone] ?? 0) + 1;
      return acc;
    }, {});
  }, [graph]);
  const labelIds = useMemo(() => {
    const ids = new Set(
      [...(graph?.nodes ?? [])]
        .sort((a, b) => b.degree - a.degree)
        .slice(0, 10)
        .map((node) => node.id)
    );
    if (graph?.root) ids.add(graph.root);
    return ids;
  }, [graph]);

  useEffect(() => {
    if (!containerRef.current || !graph?.nodes.length) return;

    cyRef.current?.destroy();
    const maxDegree = Math.max(1, ...graph.nodes.map((node) => node.degree));
    const elements: cytoscape.ElementDefinition[] = [
      ...graph.nodes.map((node) => {
        const tone = entityTone(node);
        const isRoot = node.id === graph.root;
        const size = isRoot ? 46 : Math.max(26, Math.min(58, 24 + (Math.sqrt(node.degree) / Math.sqrt(maxDegree)) * 34));
        const label = node.label.length > 28 ? `${node.label.slice(0, 27)}...` : node.label;
        return {
          data: {
            id: node.id,
            label,
            displayLabel: labelIds.has(node.id) ? label : "",
            color: toneColor(tone),
            typeLabel: entityTypeLabel((node.types[0] ?? "unknown").toLowerCase()),
            degree: node.degree,
            size
          },
          classes: `${tone} ${isRoot ? "root" : ""}`
        };
      }),
      ...graph.edges.map((edge, index) => ({
        data: {
          id: `${edge.source}__${edge.target}__${index}`,
          source: edge.source,
          target: edge.target,
          label: edge.relation.replace(" [reverse]", ""),
          displayLabel: index < 8 ? edge.relation.replace(" [reverse]", "") : ""
        },
        classes: index < 8 ? "visibleLabel" : ""
      }))
    ];

    const cy = cytoscape({
      container: containerRef.current,
      elements,
      boxSelectionEnabled: false,
      autoungrabify: false,
      wheelSensitivity: 0.16,
      minZoom: 0.35,
      maxZoom: 2.5,
      style: [
        {
          selector: "node",
          style: {
            "background-color": "data(color)",
            width: "data(size)",
            height: "data(size)",
            label: "data(displayLabel)",
            color: "#132337",
            "font-size": 10,
            "font-weight": 700,
            "text-valign": "bottom",
            "text-halign": "center",
            "text-margin-y": 8,
            "text-wrap": "wrap",
            "text-max-width": "120px",
            "text-outline-width": 4,
            "text-outline-color": "#f8fbfe",
            "border-width": 2,
            "border-color": "#ffffff",
            "overlay-padding": 6
          }
        },
        {
          selector: "node.root",
          style: {
            "border-width": 5,
            "border-color": "#173f66",
            "font-size": 12
          }
        },
        {
          selector: "edge",
          style: {
            width: 1.35,
            "curve-style": "bezier",
            "target-arrow-shape": "triangle",
            "line-color": "#9aabba",
            "target-arrow-color": "#9aabba",
            opacity: 0.52,
            label: "data(displayLabel)",
            color: "#607084",
            "font-size": 9,
            "text-background-color": "#f8fbfe",
            "text-background-opacity": 0.9,
            "text-background-padding": "2px",
            "text-rotation": "autorotate"
          }
        },
        {
          selector: ".faded",
          style: {
            opacity: 0.12,
            label: ""
          }
        },
        {
          selector: "edge.highlighted",
          style: {
            width: 2.4,
            opacity: 0.95,
            "line-color": "#2867b2",
            "target-arrow-color": "#2867b2"
          }
        },
        {
          selector: "node.highlighted",
          style: {
            opacity: 1,
            "border-color": "#0e9384",
            "border-width": 4,
            label: "data(label)"
          }
        },
        {
          selector: "node.selected",
          style: {
            "border-color": "#0b665d",
            "border-width": 6,
            "font-size": 12,
            label: "data(label)"
          }
        }
      ],
      layout: {
        name: "cose",
        animate: true,
        animationDuration: 450,
        fit: true,
        padding: 58,
        nodeRepulsion: 9000,
        idealEdgeLength: 132,
        edgeElasticity: 110,
        nestingFactor: 1.2,
        gravity: 0.28,
        numIter: 900,
        randomize: true
      }
    });

    cy.on("tap", "node", (event) => {
      const nodeId = event.target.id();
      const entity = nodesById.get(nodeId);
      if (entity) onSelect(entity);
      highlightCytoscapeNeighborhood(cy, nodeId);
    });
    cy.on("tap", (event) => {
      if (event.target === cy) highlightCytoscapeNeighborhood(cy, null);
    });
    cyRef.current = cy;
    highlightCytoscapeNeighborhood(cy, selectedId ?? graph.root);

    return () => {
      cy.destroy();
      if (cyRef.current === cy) cyRef.current = null;
    };
  }, [graph, labelIds, nodesById]);

  useEffect(() => {
    if (cyRef.current) highlightCytoscapeNeighborhood(cyRef.current, selectedId ?? graph?.root ?? null);
  }, [selectedId, graph?.root]);

  if (!graph) return <LoadingBlock label="正在绘制图谱" />;
  if (!graph.nodes.length) return <div className="quietBlock">没有可展示的局部关系</div>;

  return (
    <div className="mapShell">
      <div className="mapLegend">
        {["person", "org", "event", "topic", "email", "location"].map((tone) => (
          <span key={tone}>
            <i className={`dot ${tone}`} />
            {toneLabel(tone)}
            <b>{typeCounts[tone] ?? 0}</b>
          </span>
        ))}
      </div>
      <div ref={containerRef} className="cyCanvas" />
    </div>
  );
}

function EntityDetail({ entity }: { entity: Entity | null }) {
  if (!entity) {
    return (
      <div className="quietBlock">
        <CircleDot size={18} />
        <span>选择一个实体后查看属性</span>
      </div>
    );
  }

  const entries = Object.entries(entity.properties).slice(0, 8);
  return (
    <article className="detailCard">
      <div className="detailHead">
        <div>
          <span>当前实体</span>
          <h2>{entity.label}</h2>
        </div>
        <b className={`typePill ${entityTone(entity)}`}>{entity.types.map((type) => entityTypeLabel(type)).join("、")}</b>
      </div>
      <div className="degreeLine">
        <Waypoints size={16} />
        <span>{entity.degree.toLocaleString()} 条关联</span>
      </div>
      <dl className="properties">
        {entries.map(([key, value]) => (
          <React.Fragment key={key}>
            <dt>{propertyLabel(key)}</dt>
            <dd>{propertyValueLabel(key, value)}</dd>
          </React.Fragment>
        ))}
      </dl>
    </article>
  );
}

function OverviewPage({ overview }: { overview: ReturnType<typeof useAsync<Overview>> }) {
  const data = overview.data;
  const entityTypes = Object.entries(data?.entity_types ?? {}).slice(0, 9);
  const relations = Object.entries(data?.relation_types ?? {}).slice(0, 8);

  return (
    <section className="page">
      <SectionTitle eyebrow="总览" title="当前图谱数据概况" />
      {overview.error ? <ErrorBlock message={overview.error} /> : null}
      {!data ? (
        <LoadingBlock />
      ) : (
        <>
          <div className="metricGrid">
            <Metric label="节点总数" value={data.node_count} />
            <Metric label="关系总数" value={data.edge_count} />
            <Metric label="实体类型" value={Object.keys(data.entity_types).length} />
            <Metric label="已有问答" value={data.qa_example_count} />
          </div>

          <div className="overviewGrid">
            <article className="panel">
              <h2>实体类型分布</h2>
              <div className="barList">
                {entityTypes.map(([type, count]) => (
                  <div key={type} className="barRow">
                    <span>{entityTypeLabel(type)}</span>
                    <div>
                      <i style={{ width: `${Math.max(8, (count / Math.max(...entityTypes.map(([, n]) => n))) * 100)}%` }} />
                    </div>
                    <b>{count.toLocaleString()}</b>
                  </div>
                ))}
              </div>
            </article>

            <article className="panel">
              <h2>高频关系类型</h2>
              <div className="relationList">
                {relations.map(([relation, count]) => (
                  <div key={relation} className="relationItem">
                    <span>{relation}</span>
                    <strong>{count.toLocaleString()}</strong>
                  </div>
                ))}
              </div>
            </article>

            <article className="panel panelWide">
              <h2>社区层级</h2>
              <div className="levelGrid">
                {Object.entries(data.community_levels).map(([level, item]) => (
                  <div key={level} className="levelCard">
                    <span>{level}</span>
                    <strong>{item.community_count.toLocaleString()}</strong>
                    <small>{item.assigned_node_count.toLocaleString()} 个已分配节点</small>
                  </div>
                ))}
              </div>
            </article>
          </div>
        </>
      )}
    </section>
  );
}

function ExplorePage({ initialEntity }: { initialEntity?: string | null }) {
  const datasets = useAsync<{ items: GraphDataset[] }>(() => getJson("/graph/datasets"), []);
  const [dataset, setDataset] = useState("ep");
  const [query, setQuery] = useState("");
  const [rootEntity, setRootEntity] = useState("");
  const [selectedEntity, setSelectedEntity] = useState<Entity | null>(null);
  const [depth, setDepth] = useState(2);
  const [pathSource, setPathSource] = useState("");
  const [pathTarget, setPathTarget] = useState("");
  const [pathResult, setPathResult] = useState<PathResult | null>(null);
  const [pathLoading, setPathLoading] = useState(false);
  const [pathError, setPathError] = useState<string | null>(null);

  useEffect(() => {
    if (initialEntity) {
      setDataset("current");
      setQuery(initialEntity);
      setRootEntity(initialEntity);
      setSelectedEntity(null);
    }
  }, [initialEntity]);
  const featured = useAsync<{ items: Entity[] }>(
    () => getJson("/entities/featured", { dataset, q: query.trim() || undefined, limit: 16, min_degree: 3 }),
    [dataset, query]
  );
  const subgraph = useAsync<Subgraph>(
    () => {
      if (!rootEntity) return Promise.resolve({ root: "", found: true, nodes: [], edges: [] });
      return getJson("/graph/subgraph", { entity: rootEntity, dataset, depth, limit: 100, min_neighbor_degree: 3 });
    },
    [rootEntity, dataset, depth]
  );

  useEffect(() => {
    const first = featured.data?.items[0];
    if (first && !featured.data?.items.some((entity) => entity.id === rootEntity)) {
      setRootEntity(first.id);
      setSelectedEntity(first);
    }
  }, [featured.data, rootEntity]);

  useEffect(() => {
    if (subgraph.data?.nodes.length) {
      setSelectedEntity(subgraph.data.nodes.find((node) => node.id === rootEntity) ?? subgraph.data.nodes[0]);
    }
  }, [subgraph.data, rootEntity]);

  async function findPath(event?: React.FormEvent) {
    event?.preventDefault();
    const source = pathSource.trim() || rootEntity;
    const target = pathTarget.trim();
    if (!source || !target) return;
    setPathLoading(true);
    setPathError(null);
    try {
      const result = await getJson<PathResult>("/graph/path", { dataset, source, target, max_depth: 5 });
      setPathResult(result);
    } catch (err) {
      setPathError(err instanceof Error ? err.message : String(err));
    } finally {
      setPathLoading(false);
    }
  }

  return (
    <section className="page">
      <SectionTitle eyebrow="探索" title="围绕实体查看局部关系" />
      <div className="exploreLayout">
        <aside className="panel searchPanel">
          <div className="datasetTabs compactTabs">
            {(datasets.data?.items ?? []).map((item) => (
              <button
                key={item.id}
                className={dataset === item.id ? "active" : ""}
                onClick={() => {
                  setDataset(item.id);
                  setRootEntity("");
                  setSelectedEntity(null);
                }}
              >
                {item.label}
              </button>
            ))}
          </div>
          <div className="searchBox">
            <Search size={18} />
            <input value={query} onChange={(event) => setQuery(event.target.value)} placeholder="筛选高连接度实体" />
          </div>
          <div className="resultList">
            {featured.loading ? <LoadingBlock label="正在筛选实体" /> : null}
            {featured.data?.items.map((entity) => (
              <button
                key={entity.id}
                className={entity.id === rootEntity ? "entityRow active" : "entityRow"}
                onClick={() => {
                  setRootEntity(entity.id);
                  setSelectedEntity(entity);
                }}
              >
                <span className={`dot ${entityTone(entity)}`} />
                <span>{entity.label}</span>
                <small>{entity.degree}</small>
              </button>
            ))}
          </div>
        </aside>

        <div className="panel graphPanel">
          <div className="graphHeader">
            <div>
              <span>根实体</span>
              <h2>{rootEntity || "请选择实体"}</h2>
            </div>
            <div className="depthControl">
              <span>深度</span>
              {[1, 2, 3].map((value) => (
                <button key={value} className={depth === value ? "active" : ""} onClick={() => setDepth(value)}>
                  {value}
                </button>
              ))}
            </div>
          </div>
          {subgraph.error ? <ErrorBlock message={subgraph.error} /> : null}
          <EvidenceMap graph={subgraph.data} selectedId={selectedEntity?.id ?? null} onSelect={setSelectedEntity} />
          <form className="pathFinder" onSubmit={findPath}>
            <div className="pathFinderInputs">
              <input value={pathSource} onChange={(event) => setPathSource(event.target.value)} placeholder={rootEntity || "起点实体"} />
              <input value={pathTarget} onChange={(event) => setPathTarget(event.target.value)} placeholder="终点实体" />
              <button type="submit" disabled={pathLoading || !(pathSource.trim() || rootEntity) || !pathTarget.trim()}>
                {pathLoading ? "检索中" : "多跳路径"}
              </button>
            </div>
            {pathError ? <ErrorBlock message={pathError} /> : null}
            {pathResult ? (
              <div className={pathResult.found ? "pathResult" : "pathResult empty"}>
                {pathResult.found ? (
                  pathResult.path.map((edge, index) => (
                    <React.Fragment key={`${edge.source}-${edge.target}-${index}`}>
                      <span>{edge.source}</span>
                      <b>{edge.relation.replace(" [reverse]", "")}</b>
                      {index === pathResult.path.length - 1 ? <span>{edge.target}</span> : null}
                    </React.Fragment>
                  ))
                ) : (
                  <span>{pathResult.reason === "source_or_target_not_found" ? "起点或终点不在当前数据集中" : "未在限定跳数内发现路径"}</span>
                )}
              </div>
            ) : null}
          </form>
        </div>

        <EntityDetail entity={selectedEntity} />
      </div>
    </section>
  );
}

function AnswersPage({ qa }: { qa: ReturnType<typeof useAsync<{ items: QaExample[] }>> }) {
  const [question, setQuestion] = useState("");
  const [answer, setAnswer] = useState<QaAnswer | null>(null);
  const [asking, setAsking] = useState(false);
  const [askError, setAskError] = useState<string | null>(null);
  const items = qa.data?.items ?? [];

  async function submitQuestion(event?: React.FormEvent) {
    event?.preventDefault();
    const value = question.trim();
    if (!value) return;
    setAsking(true);
    setAskError(null);
    try {
      const result = await getJson<QaAnswer>("/qa/answer", { q: value });
      setAnswer(result);
    } catch (err) {
      setAskError(err instanceof Error ? err.message : String(err));
    } finally {
      setAsking(false);
    }
  }

  return (
    <section className="page">
      <article className="panel qaConsole">
        <form className="qaAsk" onSubmit={submitQuestion}>
          <div className="searchBox">
            <Search size={18} />
            <input
              value={question}
              onChange={(event) => setQuestion(event.target.value)}
              placeholder="输入已保存的问题，系统会匹配答案和推理链"
            />
          </div>
          <button type="submit" disabled={asking || !question.trim()}>
            {asking ? "匹配中" : "查询"}
          </button>
        </form>
        {askError ? <ErrorBlock message={askError} /> : null}
        {answer ? <QaAnswerPanel answer={answer} /> : <div className="quietBlock">输入下方已有问题，或点击样例卡片填入问题。</div>}
      </article>

      {qa.error ? <ErrorBlock message={qa.error} /> : null}
      {qa.loading ? <LoadingBlock /> : null}
      <div className="answerList">
        {items.map((item) => (
          <article key={item.id} className="answerCard">
            <div>
              <span>问题 #{item.id + 1}</span>
              <small>{item.reasoning_chains.length.toLocaleString()} 条推理链</small>
            </div>
            <h2>{item.question}</h2>
            <p>{item.result}</p>
            <button
              className="textAction"
              onClick={() => {
                setQuestion(item.question);
                setAnswer(null);
              }}
            >
              填入问答框
            </button>
          </article>
        ))}
      </div>
    </section>
  );
}

function QaAnswerPanel({ answer }: { answer: QaAnswer }) {
  if (!answer.matched || !answer.item) {
    return (
      <div className="errorBlock">
        <AlertTriangle size={18} />
        <span>没有匹配到已保存问题。当前演示只支持已有 ToG 结果，不会现场调用大模型生成新答案。</span>
      </div>
    );
  }

  const chains = normalizeReasoningChains(answer.item.reasoning_chains);
  return (
    <div className="qaAnswer">
      <div className="qaMatch">
        <span>{answer.exact ? "精确命中" : "相似命中"} · 匹配度 {Math.round((answer.score ?? 0) * 100)}%</span>
        <h2>{answer.item.question}</h2>
        <p>{answer.item.result}</p>
      </div>
      <div className="chainList">
        <h3>推理链条</h3>
        {chains.length ? (
          chains.slice(0, 8).map((chain, index) => {
            const pathNodes = [chain[0]?.[0], ...chain.map((step) => step[2])].filter(Boolean);
            return (
              <div key={index} className="chainCard">
                <div className="chainHead">
                  <div>
                    <span>证据路径 #{index + 1}</span>
                    <strong>
                      {compactText(chain[0]?.[0] ?? "起点", 24)} 到 {compactText(chain.at(-1)?.[2] ?? "终点", 24)}
                    </strong>
                  </div>
                  <b>{chain.length.toLocaleString()} 跳</b>
                </div>

                <div className="chainRibbon" aria-label={`推理链条 ${index + 1}`}>
                  {pathNodes.map((node, nodeIndex) => (
                    <React.Fragment key={`${index}-${nodeIndex}-${node}`}>
                      <span className={nodeIndex === 0 || nodeIndex === pathNodes.length - 1 ? "ribbonNode endpoint" : "ribbonNode"} title={node}>
                        {compactText(node, 26)}
                      </span>
                      {chain[nodeIndex] ? (
                        <span className="ribbonRelation" title={chain[nodeIndex][1]}>
                          {compactText(chain[nodeIndex][1].replace(" [reverse]", ""), 18)}
                        </span>
                      ) : null}
                    </React.Fragment>
                  ))}
                </div>

                <ol className="chainTrace">
                  {chain.map((step, stepIndex) => (
                    <li key={`${index}-${stepIndex}`}>
                      <span className="traceIndex">{stepIndex + 1}</span>
                      <div>
                        <span className="traceRelation" title={step[1]}>{step[1].replace(" [reverse]", "")}</span>
                        <p>
                          <b title={step[0]}>{step[0]}</b>
                          <i />
                          <b title={step[2]}>{step[2]}</b>
                        </p>
                      </div>
                    </li>
                  ))}
                </ol>
              </div>
            );
          })
        ) : (
          <div className="quietBlock">该保存结果没有记录结构化推理链，仅可展示答案。</div>
        )}
      </div>
    </div>
  );
}

function ExplicitNodePage() {
  const datasets = useAsync<{ items: ExplicitDataset[] }>(
    () => getJson("/explicit-node-identification/datasets"),
    []
  );
  const [dataset, setDataset] = useState("ep");
  const [ranking, setRanking] = useState("matrix_pgtspr_top");
  const [query, setQuery] = useState("");
  const [entityType, setEntityType] = useState("");

  useEffect(() => {
    const first = datasets.data?.items[0]?.dataset;
    if (first && !datasets.data?.items.some((item) => item.dataset === dataset)) {
      setDataset(first);
    }
  }, [datasets.data, dataset]);

  const activeDataset = datasets.data?.items.find((item) => item.dataset === dataset) ?? datasets.data?.items[0];
  const rankings = useAsync<ExplicitRankings>(
    () => {
      if (!activeDataset) {
        return Promise.resolve({ dataset: "", ranking, items: [], total_available: 0 });
      }
      return getJson(`/explicit-node-identification/${activeDataset.dataset}/rankings`, {
        ranking,
        limit: 80,
        q: query.trim() || undefined,
        entity_type: entityType || undefined
      });
    },
    [activeDataset?.dataset, ranking, query, entityType]
  );

  const rankingTypes = activeDataset?.ranking_types.length
    ? activeDataset.ranking_types
    : ["matrix_pgtspr_top", "projection_prior_top", "teleport_prior_top"];
  const typeEntries = Object.entries(activeDataset?.type_counts ?? {}).slice(0, 8);

  return (
    <section className="page">
      {datasets.error ? <ErrorBlock message={datasets.error} /> : null}
      {!activeDataset ? (
        <LoadingBlock />
      ) : (
        <>
          <div className="explicitLayout">
            <article className="panel explicitSummary">
              <div className="summaryTop">
                <div>
                  <span>当前数据集</span>
                  <h2>{activeDataset.dataset}</h2>
                </div>
                <Trophy size={26} />
              </div>
              <div className="summaryWinner">
                <span>最高综合节点</span>
                <strong>{activeDataset.top_node ?? "暂无"}</strong>
                <small>{formatScore(activeDataset.top_node_score)}</small>
              </div>
              <div className="compactMetrics">
                <Metric label="候选节点" value={activeDataset.node_count} />
                <Metric label="语义边" value={activeDataset.edge_count} />
              </div>
            </article>

            <article className="panel explicitControls">
              <div className="controlHeader">
                <SlidersHorizontal size={18} />
                <h2>筛选与排序</h2>
              </div>
              <div className="datasetTabs">
                {datasets.data?.items.map((item) => (
                  <button
                    key={item.dataset}
                    className={item.dataset === activeDataset.dataset ? "active" : ""}
                    onClick={() => {
                      setDataset(item.dataset);
                      setEntityType("");
                    }}
                  >
                    {item.dataset}
                  </button>
                ))}
              </div>
              <div className="rankingTabs">
                {rankingTypes.map((item) => (
                  <button key={item} className={ranking === item ? "active" : ""} onClick={() => setRanking(item)}>
                    {rankingLabel(item)}
                  </button>
                ))}
              </div>
              <div className="filterGrid">
                <div className="searchBox">
                  <Search size={18} />
                  <input value={query} onChange={(event) => setQuery(event.target.value)} placeholder="按节点名称筛选" />
                </div>
                <select value={entityType} onChange={(event) => setEntityType(event.target.value)}>
                  <option value="">全部类型</option>
                  {Object.keys(activeDataset.type_counts).map((type) => (
                    <option key={type} value={type}>
                      {entityTypeLabel(type.toLowerCase())}
                    </option>
                  ))}
                </select>
              </div>
            </article>

            <article className="panel typePanel">
              <h2>节点类型分布</h2>
              <div className="barList">
                {typeEntries.map(([type, count]) => (
                  <div key={type} className="barRow">
                    <span>{entityTypeLabel(type.toLowerCase())}</span>
                    <div>
                      <i style={{ width: `${Math.max(8, (count / Math.max(...typeEntries.map(([, n]) => n))) * 100)}%` }} />
                    </div>
                    <b>{count.toLocaleString()}</b>
                  </div>
                ))}
              </div>
            </article>
          </div>

          <article className="panel rankingPanel">
            <div className="tableTitle">
              <div>
                <span>{rankingLabel(rankings.data?.ranking ?? ranking)}</span>
                <h2>识别结果</h2>
              </div>
              <small>已展示 {rankings.data?.items.length ?? 0}，共 {rankings.data?.total_available ?? 0}</small>
            </div>
            {rankings.error ? <ErrorBlock message={rankings.error} /> : null}
            {rankings.loading ? <LoadingBlock label="正在读取排名" /> : null}
            <div className="rankTable" role="table" aria-label="显式节点识别排名">
              <div className="rankHead" role="row">
                <span>排名</span>
                <span>节点</span>
                <span>类型</span>
                <span>得分</span>
                <span>度数</span>
                <span>先验</span>
              </div>
              {rankings.data?.items.map((item) => (
                <div key={`${item.rank}-${item.entity_id}`} className="rankRow" role="row">
                  <b>#{item.rank}</b>
                  <div className="rankNode">
                    <span className={`dot ${nodeTone(item.type)}`} />
                    <strong>{item.name}</strong>
                    <small>实体编号：{item.entity_id}</small>
                  </div>
                  <span className={`typePill ${nodeTone(item.type)}`}>{entityTypeLabel(item.type.toLowerCase())}</span>
                  <span>{formatScore(item.score)}</span>
                  <span>{item.metrics.degree.toLocaleString()}</span>
                  <span>{formatScore(item.metrics.projection_prior)}</span>
                </div>
              ))}
            </div>
          </article>
        </>
      )}
    </section>
  );
}

function CommunitiesPage({
  communities,
  onExploreNode
}: {
  communities: ReturnType<typeof useAsync<Communities>>;
  onExploreNode: (nodeId: string) => void;
}) {
  const [selectedCommunityId, setSelectedCommunityId] = useState<string | null>(null);
  const [typeFilter, setTypeFilter] = useState("");
  const selectedCommunity = communities.data?.communities.find((item) => item.community_id === selectedCommunityId)
    ?? communities.data?.communities[0];

  useEffect(() => {
    if (!selectedCommunityId && communities.data?.communities[0]) {
      setSelectedCommunityId(communities.data.communities[0].community_id);
    }
  }, [communities.data, selectedCommunityId]);

  const detail = useAsync<CommunityDetail>(
    () => {
      if (!selectedCommunity) {
        return Promise.resolve({
          level: "final",
          community_id: "",
          node_count: 0,
          theme: "",
          basis: "",
          dominant_types: {},
          representative_nodes: [],
          nodes: []
        });
      }
      return getJson("/communities", { level: "final", community_id: selectedCommunity.community_id, limit: 500 });
    },
    [selectedCommunity?.community_id]
  );

  const typeOptions = Object.keys(detail.data?.dominant_types ?? {});
  const visibleNodes = useMemo(() => {
    const nodes = detail.data?.nodes ?? [];
    if (!typeFilter) return nodes;
    return nodes.filter((node) => node.type.toLowerCase() === typeFilter);
  }, [detail.data, typeFilter]);

  return (
    <section className="page">
      <SectionTitle eyebrow="社区" title="查看图谱社区划分" />
      {communities.error ? <ErrorBlock message={communities.error} /> : null}
      {communities.loading ? <LoadingBlock /> : null}
      <div className="communityWorkbench">
        <div className="communityGrid">
          {communities.data?.communities.map((community) => (
            <button
              key={community.community_id}
              className={community.community_id === selectedCommunity?.community_id ? "communityCard active" : "communityCard"}
              onClick={() => {
                setSelectedCommunityId(community.community_id);
                setTypeFilter("");
              }}
            >
              <span>关系群组</span>
              <strong>{community.theme}</strong>
              <p>{community.basis}</p>
              <div className="communityMeta">
                <b>{community.node_count.toLocaleString()} 个节点</b>
                <small>
                  {Object.entries(community.dominant_types)
                    .map(([type, count]) => `${entityTypeLabel(type)} ${count}`)
                    .join("、")}
                </small>
              </div>
              <ul>
                {(community.representative_nodes.length ? community.representative_nodes : community.sample_nodes.map((node) => node.id)).map((node) => (
                  <li key={`${community.community_id}-${node}`}>
                    <b>代表</b>
                    <span>{node}</span>
                  </li>
                ))}
              </ul>
            </button>
          ))}
        </div>

        <aside className="panel communityDetail">
          {!selectedCommunity ? (
            <LoadingBlock />
          ) : (
            <>
              <div className="detailHead">
                <div>
                  <span>当前关系群组</span>
                  <h2>{selectedCommunity.theme}</h2>
                </div>
                <b>{(detail.data?.node_count ?? selectedCommunity.node_count).toLocaleString()} 节点</b>
              </div>
              <p>{selectedCommunity.basis}</p>
              <div className="rankingTabs compactTabs">
                <button className={!typeFilter ? "active" : ""} onClick={() => setTypeFilter("")}>全部</button>
                {typeOptions.map((type) => (
                  <button key={type} className={typeFilter === type ? "active" : ""} onClick={() => setTypeFilter(type)}>
                    {entityTypeLabel(type)} {detail.data?.dominant_types[type]}
                  </button>
                ))}
              </div>
              {detail.loading ? <LoadingBlock label="正在读取社区节点" /> : null}
              {detail.error ? <ErrorBlock message={detail.error} /> : null}
              <div className="communityNodeList">
                {visibleNodes.map((node) => (
                  <button key={`${selectedCommunity.community_id}-${node.id}`} onClick={() => onExploreNode(node.id)}>
                    <span className={`dot ${nodeTone(node.type)}`} />
                    <strong>{node.id}</strong>
                    <small>{entityTypeLabel(node.type.toLowerCase())}</small>
                  </button>
                ))}
              </div>
            </>
          )}
        </aside>
      </div>
    </section>
  );
}

function PtTopologyMap({
  graph,
  selectedId,
  onSelect
}: {
  graph: PtSubgraph | null;
  selectedId: string | null;
  onSelect: (node: PtNode) => void;
}) {
  const containerRef = useRef<HTMLDivElement | null>(null);
  const cyRef = useRef<cytoscape.Core | null>(null);
  const nodesById = useMemo(() => new Map((graph?.nodes ?? []).map((node) => [node.id, node])), [graph]);

  useEffect(() => {
    if (!containerRef.current || !graph?.nodes.length) return;

    cyRef.current?.destroy();
    const maxScore = Math.max(0.01, ...graph.nodes.map((node) => node.final_importance_score ?? node.importance?.final_importance_score ?? node.importance_score ?? 0));
    const maxDegree = Math.max(1, ...graph.nodes.map((node) => node.degree ?? 0));
    const elements: cytoscape.ElementDefinition[] = [
      ...graph.nodes.map((node) => {
        const score = node.final_importance_score ?? node.importance?.final_importance_score ?? node.importance_score ?? 0;
        const degree = node.degree ?? 0;
        const isRoot = node.id === graph.root;
        const label = compactText(node.name || node.id, 18);
        const size = isRoot ? 50 : Math.max(24, Math.min(54, 24 + (score / maxScore) * 18 + (Math.sqrt(degree) / Math.sqrt(maxDegree)) * 10));
        return {
          data: {
            id: node.id,
            label,
            displayLabel: isRoot || score > maxScore * 0.65 ? label : "",
            color: ptVoltageColor(node.voltage_kv),
            borderColor: ptNodeTypeColor(node.type),
            size
          },
          classes: isRoot ? "root" : ""
        };
      }),
      ...graph.edges.map((edge, index) => ({
        data: {
          id: `${edge.source}_${edge.target}_${index}`,
          source: edge.source,
          target: edge.target,
          label: edge.relation,
          displayLabel: index < 10 ? edge.relation : ""
        }
      }))
    ];

    const cy = cytoscape({
      container: containerRef.current,
      elements,
      boxSelectionEnabled: false,
      wheelSensitivity: 0.16,
      minZoom: 0.25,
      maxZoom: 2.8,
      style: [
        {
          selector: "node",
          style: {
            "background-color": "data(color)",
            width: "data(size)",
            height: "data(size)",
            label: "data(displayLabel)",
            color: "#132337",
            "font-size": 10,
            "font-weight": 800,
            "text-valign": "bottom",
            "text-halign": "center",
            "text-margin-y": 8,
            "text-outline-width": 4,
            "text-outline-color": "#f8fbfe",
            "border-width": 3,
            "border-color": "data(borderColor)"
          }
        },
        {
          selector: "node.root",
          style: {
            "border-width": 6,
            "border-color": "#111827",
            label: "data(label)",
            "font-size": 12
          }
        },
        {
          selector: "edge",
          style: {
            width: 1.5,
            "curve-style": "bezier",
            "line-color": "#9aabba",
            opacity: 0.48,
            label: "data(displayLabel)",
            color: "#607084",
            "font-size": 8,
            "text-background-color": "#f8fbfe",
            "text-background-opacity": 0.88,
            "text-background-padding": "2px",
            "text-rotation": "autorotate"
          }
        },
        {
          selector: ".faded",
          style: { opacity: 0.12, label: "" }
        },
        {
          selector: "node.highlighted",
          style: { opacity: 1, label: "data(label)", "border-width": 5 }
        },
        {
          selector: "edge.highlighted",
          style: { opacity: 0.9, width: 2.4, "line-color": "#2867b2" }
        },
        {
          selector: "node.selected",
          style: { label: "data(label)", "border-color": "#0b665d", "border-width": 7 }
        }
      ],
      layout: {
        name: "cose",
        animate: true,
        animationDuration: 420,
        fit: true,
        padding: 54,
        nodeRepulsion: 9800,
        idealEdgeLength: 118,
        edgeElasticity: 100,
        gravity: 0.24,
        numIter: 900,
        randomize: true
      }
    });

    cy.on("tap", "node", (event) => {
      const nodeId = event.target.id();
      const node = nodesById.get(nodeId);
      if (node) onSelect(node);
      highlightCytoscapeNeighborhood(cy, nodeId);
    });
    cy.on("tap", (event) => {
      if (event.target === cy) highlightCytoscapeNeighborhood(cy, null);
    });
    cyRef.current = cy;
    highlightCytoscapeNeighborhood(cy, selectedId ?? graph.root);

    return () => {
      cy.destroy();
      if (cyRef.current === cy) cyRef.current = null;
    };
  }, [graph, nodesById]);

  useEffect(() => {
    if (cyRef.current) highlightCytoscapeNeighborhood(cyRef.current, selectedId ?? graph?.root ?? null);
  }, [selectedId, graph?.root]);

  if (!graph) return <LoadingBlock label="正在绘制电网拓扑" />;
  if (!graph.found) return <div className="quietBlock">当前节点不在电网拓扑数据中</div>;
  if (!graph.nodes.length) return <div className="quietBlock">没有可展示的拓扑邻域</div>;

  return (
    <div className="mapShell ptMapShell">
      <div className="mapLegend">
        {[
          ["substation", "变电站"],
          ["power_plant", "电厂"],
          ["switching_station", "开关站"],
          ["line_endpoint", "线路端点"]
        ].map(([type, label]) => (
          <span key={type}>
            <i className="dot" style={{ background: ptNodeTypeColor(type) }} />
            {label}
          </span>
        ))}
      </div>
      <div ref={containerRef} className="cyCanvas" />
    </div>
  );
}

function chinaFeaturePolygons(feature: ChinaGeoFeature): GeoPolygon[] {
  const coordinates = feature.geometry?.coordinates;
  if (!Array.isArray(coordinates)) return [];
  if (feature.geometry?.type === "Polygon") return [coordinates as GeoPolygon];
  if (feature.geometry?.type === "MultiPolygon") return coordinates as GeoPolygon[];
  return [];
}

function computeChinaBounds() {
  let minLon = Number.POSITIVE_INFINITY;
  let maxLon = Number.NEGATIVE_INFINITY;
  let minLat = Number.POSITIVE_INFINITY;
  let maxLat = Number.NEGATIVE_INFINITY;

  CHINA_GEO.features?.forEach((feature) => {
    chinaFeaturePolygons(feature).forEach((polygon) => {
      polygon.forEach((ring) => {
        ring.forEach(([lon, lat]) => {
          minLon = Math.min(minLon, lon);
          maxLon = Math.max(maxLon, lon);
          minLat = Math.min(minLat, lat);
          maxLat = Math.max(maxLat, lat);
        });
      });
    });
  });

  if (!Number.isFinite(minLon)) {
    return { min_lon: 73, max_lon: 135, min_lat: 18, max_lat: 54 };
  }
  return { min_lon: minLon, max_lon: maxLon, min_lat: minLat, max_lat: maxLat };
}

const CHINA_MAP_BOUNDS = computeChinaBounds();

function ChinaPowerMap({
  data,
  selectedId,
  onSelect,
  onReset
}: {
  data: PtGeoMapResult | null;
  selectedId: string | null;
  onSelect: (node: PtGeoNode) => void;
  onReset: () => void;
}) {
  const chartRef = useRef<HTMLDivElement | null>(null);
  const nodes = data?.nodes ?? [];
  const edges = data?.edges ?? [];
  const maxScore = Math.max(0.01, ...nodes.map((node) => node.final_importance_score || node.importance_score || 0));
  const selectedNode = nodes.find((node) => node.id === selectedId);
  const selectedProvinceFeature = provinceFeatureForName(selectedNode?.province);
  const selectedProvinceCode = selectedProvinceFeature?.properties?.adcode ? String(selectedProvinceFeature.properties.adcode) : "";
  const selectedProvinceName = selectedProvinceFeature?.properties?.name ?? selectedNode?.province ?? "";
  const [detailGeo, setDetailGeo] = useState<ChinaGeoCollection | null>(null);
  const [detailCode, setDetailCode] = useState("");
  const [detailError, setDetailError] = useState("");
  const [cityGeo, setCityGeo] = useState<ChinaGeoCollection | null>(null);
  const [cityCode, setCityCode] = useState("");
  const [cityError, setCityError] = useState("");

  useEffect(() => {
    let alive = true;
    if (!selectedProvinceCode) {
      setDetailGeo(null);
      setDetailCode("");
      setDetailError("");
      return () => {
        alive = false;
      };
    }
    fetch(`/maps/provinces/${selectedProvinceCode}_full.json`)
      .then((response) => {
        if (!response.ok) throw new Error("未找到省内明细地图");
        return response.json();
      })
      .then((value: ChinaGeoCollection) => {
        if (!alive) return;
        setDetailGeo(value);
        setDetailCode(selectedProvinceCode);
        setDetailError("");
      })
      .catch((error: unknown) => {
        if (!alive) return;
        setDetailGeo(null);
        setDetailCode("");
        setDetailError(error instanceof Error ? error.message : "省内明细地图加载失败");
      });
    return () => {
      alive = false;
    };
  }, [selectedProvinceCode]);

  const selectedCityFeature = detailGeo?.features?.find((feature) => {
    const featureName = normalizeProvinceName(feature.properties?.name);
    const cityName = normalizeProvinceName(selectedNode?.city);
    return Boolean(cityName && featureName === cityName && feature.properties?.adcode);
  }) ?? null;
  const selectedCityCode = selectedCityFeature?.properties?.adcode ? String(selectedCityFeature.properties.adcode) : "";
  const selectedCityName = selectedCityFeature?.properties?.name ?? selectedNode?.city ?? "";

  useEffect(() => {
    let alive = true;
    if (!selectedCityCode) {
      setCityGeo(null);
      setCityCode("");
      setCityError("");
      return () => {
        alive = false;
      };
    }
    fetch(`/maps/cities/${selectedCityCode}_full.json`)
      .then((response) => {
        if (!response.ok) throw new Error("未找到市内区县地图");
        return response.json();
      })
      .then((value: ChinaGeoCollection) => {
        if (!alive) return;
        setCityGeo(value);
        setCityCode(selectedCityCode);
        setCityError("");
      })
      .catch((error: unknown) => {
        if (!alive) return;
        setCityGeo(null);
        setCityCode("");
        setCityError(error instanceof Error ? error.message : "市内区县地图加载失败");
      });
    return () => {
      alive = false;
    };
  }, [selectedCityCode]);

  const detailReady = Boolean(detailGeo && detailCode === selectedProvinceCode);
  const cityReady = Boolean(cityGeo && cityCode === selectedCityCode);
  const activeMapName = cityReady ? `city-${cityCode}` : detailReady ? `province-${detailCode}` : "china-power";
  const activeGeo = cityReady ? cityGeo : detailReady ? detailGeo : CHINA_GEO;
  const activeNodes = cityReady
    ? nodes.filter((node) => normalizeProvinceName(node.city) === normalizeProvinceName(selectedCityName))
    : detailReady
    ? nodes.filter((node) => normalizeProvinceName(node.province) === normalizeProvinceName(selectedProvinceName))
    : nodes;
  const activeNodeIds = new Set(activeNodes.map((node) => node.id));
  const activeEdges = detailReady
    ? edges.filter((edge) => activeNodeIds.has(edge.source) && activeNodeIds.has(edge.target))
    : edges;

  useEffect(() => {
    if (!chartRef.current || !data || !activeNodes.length) return;
    if (!chinaMapRegistered) {
      echarts.registerMap("china-power", CHINA_GEO as never);
      chinaMapRegistered = true;
    }
    if (detailReady || cityReady) {
      echarts.registerMap(activeMapName, activeGeo as never);
    }

    const chart = echarts.init(chartRef.current, undefined, { renderer: "canvas" });
    const nodeData = activeNodes.map((node) => {
      const score = node.final_importance_score || node.importance_score || 0;
      return {
        name: node.name || node.id,
        value: [node.lon, node.lat, score],
        node,
        itemStyle: {
          color: ptVoltageColor(node.voltage_kv),
          borderColor: node.id === selectedId ? "#ffffff" : "rgba(255,255,255,0.86)",
          borderWidth: node.id === selectedId ? 3 : 1.5,
          shadowColor: ptVoltageColor(node.voltage_kv),
          shadowBlur: node.id === selectedId ? 16 : 7
        }
      };
    });
    const lineData = activeEdges.map((edge) => {
      const active = edge.source === selectedId || edge.target === selectedId;
      return {
        coords: [
          [edge.source_lon, edge.source_lat],
          [edge.target_lon, edge.target_lat]
        ],
        lineStyle: {
          color: active ? "rgba(45, 212, 191, 0.92)" : "rgba(37, 99, 168, 0.34)",
          width: active ? 2.3 : 0.9,
          opacity: active ? 0.95 : 0.42
        }
      };
    });
    const selectedData = selectedNode
      ? [{
          name: selectedNode.name || selectedNode.id,
          value: [selectedNode.lon, selectedNode.lat, selectedNode.final_importance_score || selectedNode.importance_score || 0],
          node: selectedNode
        }]
      : [];

    chart.setOption({
      backgroundColor: "transparent",
      animationDuration: 700,
      tooltip: {
        trigger: "item",
        borderWidth: 0,
        backgroundColor: "rgba(15, 23, 42, 0.92)",
        textStyle: { color: "#f8fafc", fontSize: 13 },
        padding: [10, 12],
        formatter: (params: { data?: { node?: PtGeoNode } }) => {
          const node = params.data?.node;
          if (!node) return "";
          const place = [node.province, node.city].filter(Boolean).join("、") || "暂无行政区";
          const voltage = node.voltage_kv ? `${node.voltage_kv}kV` : "未知电压";
          const score = formatScore(node.final_importance_score || node.importance_score || 0);
          return `<strong>${node.name || node.id}</strong><br/>${place}<br/>${voltage}，关键性 ${score}`;
        }
      },
      geo: {
        map: activeMapName,
        roam: true,
        zoom: cityReady ? 1.02 : detailReady ? 1.08 : 1.18,
        center: detailReady || cityReady ? undefined : [104.2, 35.8],
        scaleLimit: { min: detailReady || cityReady ? 0.75 : 0.9, max: detailReady || cityReady ? 10 : 5 },
        label: {
          show: true,
          color: "rgba(79, 96, 120, 0.62)",
          fontSize: cityReady ? 13 : detailReady ? 12 : 11,
          fontWeight: 700
        },
        emphasis: {
          label: { show: true, color: "#173f66", fontSize: 13, fontWeight: 900 },
          itemStyle: { areaColor: "#d7ecff", borderColor: "#2563a8", borderWidth: 1.2 }
        },
        itemStyle: {
          areaColor: "#eef6fb",
          borderColor: "rgba(95, 119, 147, 0.72)",
          borderWidth: 0.75,
          shadowColor: "rgba(15, 23, 42, 0.12)",
          shadowBlur: 14,
          shadowOffsetY: 8
        }
      },
      series: [
        {
          name: "电网线路",
          type: "lines",
          coordinateSystem: "geo",
          data: lineData,
          zlevel: 2,
          silent: true,
          effect: { show: true, period: 5, trailLength: 0.18, symbolSize: 3 },
          lineStyle: { curveness: 0.08 }
        },
        {
          name: "关键节点",
          type: "scatter",
          coordinateSystem: "geo",
          data: nodeData,
          zlevel: 3,
          symbol: "circle",
          symbolSize: (value: number[]) => {
            const score = value[2] || 0;
            return Math.max(7, Math.min(17, 7 + (score / maxScore) * 10));
          },
          emphasis: {
            scale: 1.6,
            label: {
              show: true,
              formatter: "{b}",
              position: "top",
              color: "#132337",
              fontSize: 12,
              fontWeight: 900,
              backgroundColor: "rgba(255,255,255,0.86)",
              borderRadius: 4,
              padding: [3, 6]
            }
          }
        },
        {
          name: "选中节点",
          type: "effectScatter",
          coordinateSystem: "geo",
          data: selectedData,
          zlevel: 4,
          rippleEffect: { scale: 4.2, brushType: "stroke" },
          symbolSize: 18,
          itemStyle: { color: "#0f766e", shadowBlur: 18, shadowColor: "#14b8a6" },
          label: {
            show: Boolean(selectedNode),
            formatter: "{b}",
            position: "right",
            color: "#0f172a",
            fontSize: 13,
            fontWeight: 900,
            backgroundColor: "rgba(255,255,255,0.88)",
            borderColor: "rgba(14, 116, 144, 0.28)",
            borderWidth: 1,
            borderRadius: 5,
            padding: [4, 7]
          }
        }
      ]
    });

    const clickHandler = (params: { data?: { node?: PtGeoNode } } | unknown) => {
      const data = (params as { data?: { node?: PtGeoNode } }).data;
      const node = data?.node;
      if (node) onSelect(node);
    };
    chart.on("click", clickHandler);
    const resizeObserver = new ResizeObserver(() => chart.resize());
    resizeObserver.observe(chartRef.current);

    return () => {
      resizeObserver.disconnect();
      chart.off("click", clickHandler);
      chart.dispose();
    };
  }, [data, activeNodes, activeEdges, activeMapName, activeGeo, detailReady, cityReady, selectedId, selectedNode, maxScore, onSelect]);

  if (!data) return <LoadingBlock label="正在绘制全国电网分布" />;
  if (!nodes.length) return <div className="quietBlock">当前筛选条件下没有可映射的经纬度节点。</div>;

  return (
    <div className="chinaMapShell">
      <div ref={chartRef} className="chinaMapChart" role="img" aria-label="中国范围电网关键节点分布" />
      <div className="chinaMapInfo">
        <div>
          <span>{cityReady ? "市内区县明细" : detailReady ? "省内市级明细" : "全国地理映射"}</span>
          <h2>{selectedNode?.name ?? "关键节点分布"}</h2>
          <p>
            {selectedNode
              ? cityReady
                ? `${selectedCityName}，已绘制区县边界`
                : detailReady
                ? `${selectedProvinceName}，已绘制市级边界`
                : [selectedNode.province, selectedNode.city].filter(Boolean).join("、")
              : "按经纬度展示关键变电站、电厂和相邻线路。"}
          </p>
          {cityError || detailError ? <small>{cityError || detailError}</small> : null}
          {selectedNode ? (
            <button className="mapResetButton" type="button" onClick={onReset}>
              返回全国地图
            </button>
          ) : null}
        </div>
        <div className="geoLegend">
          <span><i style={{ background: "#dc2626" }} />1000kV</span>
          <span><i style={{ background: "#d97706" }} />500kV+</span>
          <span><i style={{ background: "#2563a8" }} />220kV+</span>
          <span><i style={{ background: "#0e9384" }} />110kV+</span>
        </div>
      </div>
    </div>
  );
}

function PowerTopologyPage() {
  const overview = useAsync<PtOverview>(() => getJson("/powertopology/overview"), []);
  const communities = useAsync<PtCommunityList>(() => getJson("/powertopology/communities", { limit: 48 }), []);
  const [query, setQuery] = useState("");
  const [nodeType, setNodeType] = useState("substation");
  const [province, setProvince] = useState("");
  const [minVoltage, setMinVoltage] = useState(0);
  const [sortBy, setSortBy] = useState("final_importance_score");
  const [selectedNode, setSelectedNode] = useState<PtNode | null>(null);
  const [selectedCommunityId, setSelectedCommunityId] = useState<string | null>(null);
  const activeCommunityId = selectedCommunityId || selectedNode?.community_id || "";

  const importance = useAsync<PtImportanceResult>(
    () => getJson("/powertopology/importance", {
      limit: 80,
      q: query.trim() || undefined,
      node_type: nodeType || undefined,
      province: province.trim() || undefined,
      min_voltage: minVoltage || undefined,
      sort_by: sortBy
    }),
    [query, nodeType, province, minVoltage, sortBy]
  );

  useEffect(() => {
    const selectedMatches = ptNodeMatchesFilters(selectedNode, { query, nodeType, province, minVoltage });
    if (selectedNode && !selectedMatches) {
      setSelectedNode(null);
      setSelectedCommunityId(null);
    }
  }, [selectedNode, query, nodeType, province, minVoltage]);

  const selectedNodeForGeo = ptNodeMatchesFilters(selectedNode, { query, nodeType, province, minVoltage }) ? selectedNode?.id : undefined;

  const subgraph = useAsync<PtSubgraph>(
    () => {
      if (!selectedNode?.id) return Promise.resolve({ root: "", found: true, nodes: [], edges: [] });
      return getJson("/powertopology/subgraph", { entity: selectedNode.id, depth: 2, limit: 110 });
    },
    [selectedNode?.id]
  );

  const geoMap = useAsync<PtGeoMapResult>(
    () => getJson("/powertopology/geo", {
      limit: 180,
      q: query.trim() || undefined,
      node_type: nodeType || undefined,
      province: province.trim() || undefined,
      min_voltage: minVoltage || undefined,
      sort_by: sortBy,
      selected_node: selectedNodeForGeo
    }),
    [query, nodeType, province, minVoltage, sortBy, selectedNodeForGeo]
  );

  const communityDetail = useAsync<PtCommunityDetail>(
    () => {
      if (!activeCommunityId) return Promise.resolve({ community_id: "", node_count: 0, type_counts: {}, nodes: [] });
      return getJson(`/powertopology/communities/${activeCommunityId}`, { limit: 80 });
    },
    [activeCommunityId]
  );

  const typeEntries = Object.entries(overview.data?.type_counts ?? {}).slice(0, 4);
  const selectedScore = selectedNode?.final_importance_score ?? selectedNode?.importance?.final_importance_score ?? 0;

  return (
    <section className="page">
      <SectionTitle eyebrow="电网" title="电网拓扑与关键节点识别" />
      {overview.error ? <ErrorBlock message={overview.error} /> : null}
      {!overview.data ? (
        <LoadingBlock />
      ) : (
        <>
          <div className="metricGrid ptMetrics">
            <Metric label="电网节点" value={overview.data.node_count} />
            <Metric label="拓扑关系" value={overview.data.edge_count} />
            <Metric label="关系群组" value={overview.data.community_count} />
            <Metric label="关键评分节点" value={overview.data.importance_node_count} />
          </div>

          <article className="panel ptControlBar">
            <div className="controlHeader">
              <SlidersHorizontal size={19} />
              <h2>关键节点筛选</h2>
            </div>
            <div className="searchBox">
              <Search size={18} />
              <input value={query} onChange={(event) => setQuery(event.target.value)} placeholder="按站点名称筛选" />
            </div>
            <div className="filterStack">
              <select value={nodeType} onChange={(event) => setNodeType(event.target.value)}>
                <option value="">全部节点</option>
                {typeEntries.map(([type]) => (
                  <option key={type} value={type}>{ptNodeTypeLabel(type)}</option>
                ))}
              </select>
              <input value={province} onChange={(event) => setProvince(event.target.value)} placeholder="省份，如 广东" />
              <select value={minVoltage} onChange={(event) => setMinVoltage(Number(event.target.value))}>
                <option value={0}>全部电压</option>
                <option value={110}>110kV 及以上</option>
                <option value={220}>220kV 及以上</option>
                <option value={500}>500kV 及以上</option>
                <option value={750}>750kV 及以上</option>
              </select>
              <select value={sortBy} onChange={(event) => setSortBy(event.target.value)}>
                <option value="final_importance_score">综合关键性</option>
                <option value="topology_core_score">拓扑核心性</option>
                <option value="boundary_gateway_score">跨群组联络性</option>
                <option value="voltage_hub_score">高压枢纽性</option>
                <option value="source_access_score">电源接入性</option>
                <option value="betweenness_score">通道桥梁性</option>
              </select>
            </div>
            <div className="ptTypeList">
              {typeEntries.map(([type, count]) => (
                <span key={type}>
                  <i style={{ background: ptNodeTypeColor(type) }} />
                  {ptNodeTypeLabel(type)}
                  <b>{count.toLocaleString()}</b>
                </span>
              ))}
            </div>
          </article>

          <div className="ptUpperGrid">
            <article className="panel ptGeoPanel">
              <div className="tableTitle">
                <div>
                  <span>地理分布</span>
                  <h2>中国范围电网关键节点分布</h2>
                </div>
                <small>{geoMap.data?.nodes.length ?? 0} 个映射节点，{geoMap.data?.edges.length ?? 0} 条线路</small>
              </div>
              {geoMap.error ? <ErrorBlock message={geoMap.error} /> : null}
              <ChinaPowerMap
                data={geoMap.data}
                selectedId={selectedNode?.id ?? null}
                onSelect={(node) => {
                  setSelectedNode(node);
                  setSelectedCommunityId(node.community_id || null);
                }}
                onReset={() => {
                  setSelectedNode(null);
                  setSelectedCommunityId(null);
                }}
              />
            </article>

            <article className="panel ptRankingPanel">
              <div className="tableTitle">
                <div>
                  <span>关键节点</span>
                  <h2>关键节点排名</h2>
                </div>
                <small>已展示 {importance.data?.items.length ?? 0}，共 {importance.data?.total_available ?? 0}</small>
              </div>
              {importance.error ? <ErrorBlock message={importance.error} /> : null}
              {importance.loading ? <LoadingBlock label="正在读取关键节点" /> : null}
              <div className="ptRankList">
                {importance.data?.items.map((item) => (
                  <button
                    key={item.node_id}
                    className={selectedNode?.id === item.node_id ? "ptRankItem active" : "ptRankItem"}
                    onClick={() => {
                      setSelectedNode(ptNodeFromImportance(item));
                      setSelectedCommunityId(item.community_id);
                    }}
                  >
                    <b>#{item.rank}</b>
                    <span className="ptRankName">
                      <strong>{item.name}</strong>
                      <small>{item.province}{item.city ? `、${item.city}` : ""}</small>
                    </span>
                    <span className="ptVoltage" style={{ color: ptVoltageColor(item.voltage_kv) }}>
                      {item.voltage_kv ? `${item.voltage_kv}kV` : "未知"}
                    </span>
                    <span className="ptScore">{formatScore(item.final_importance_score)}</span>
                  </button>
                ))}
              </div>
            </article>
          </div>

          <div className="ptLowerGrid">
            <article className="panel ptGraphPanel">
              <div className="graphHeader">
                <div>
                  <span>拓扑邻域</span>
                  <h2>{selectedNode?.name || "请选择关键节点"}</h2>
                </div>
                <b className="ptScoreBadge">{formatScore(selectedScore)}</b>
              </div>
              {subgraph.error ? <ErrorBlock message={subgraph.error} /> : null}
              <PtTopologyMap graph={subgraph.data} selectedId={selectedNode?.id ?? null} onSelect={setSelectedNode} />
            </article>

            <aside className="panel ptDetailPanel">
              <div className="detailHead">
                <div>
                  <span>节点解释</span>
                  <h2>{selectedNode?.name ?? "暂无选择"}</h2>
                </div>
                {selectedNode ? <b>{ptNodeTypeLabel(selectedNode.type)}</b> : null}
              </div>
              {selectedNode ? (
                <>
                  <div className="ptExplainGrid">
                    <span>综合关键性<b>{formatScore(selectedScore)}</b></span>
                    <span>电压等级<b>{selectedNode.voltage_kv ? `${selectedNode.voltage_kv}kV` : "未知"}</b></span>
                    <span>连接度<b>{selectedNode.degree?.toLocaleString() ?? 0}</b></span>
                    <span>所属群组<b>{selectedNode.community_id || "未分组"}</b></span>
                  </div>
                  <p className="ptLocation">{[selectedNode.province, selectedNode.city, selectedNode.district].filter(Boolean).join("、") || "暂无行政区信息"}</p>
                </>
              ) : (
                <div className="quietBlock">点击左侧排名节点后查看关键性解释。</div>
              )}

              <div className="ptCommunityBlock">
                <div className="tableTitle">
                  <div>
                    <span>关系群组</span>
                    <h2>相关关系群组</h2>
                  </div>
                </div>
                <div className="ptCommunityChips">
                  {communities.data?.communities.slice(0, 18).map((community) => (
                    <button
                      key={community.community_id}
                      className={activeCommunityId === community.community_id ? "active" : ""}
                      onClick={() => setSelectedCommunityId(community.community_id)}
                    >
                      <strong>{community.top_node || "未命名群组"}</strong>
                      <small>{community.node_count.toLocaleString()} 节点</small>
                    </button>
                  ))}
                </div>
                {communityDetail.loading ? <LoadingBlock label="正在读取群组节点" /> : null}
                <div className="ptCommunityNodes">
                  {communityDetail.data?.nodes.slice(0, 12).map((node) => (
                    <button
                      key={node.id}
                      onClick={() => {
                        setSelectedNode(node);
                        setSelectedCommunityId(node.community_id || activeCommunityId);
                      }}
                    >
                      <span style={{ background: ptVoltageColor(node.voltage_kv) }} />
                      <strong>{node.name || node.id}</strong>
                      <small>{node.voltage_kv ? `${node.voltage_kv}kV` : ptNodeTypeLabel(node.type)}</small>
                    </button>
                  ))}
                </div>
              </div>
            </aside>
          </div>
        </>
      )}
    </section>
  );
}

function App() {
  const [page, setPage] = useState<Page>("overview");
  const [exploreEntity, setExploreEntity] = useState<string | null>(null);
  const overview = useAsync<Overview>(() => getJson("/graph/overview"), []);
  const qa = useAsync<{ items: QaExample[] }>(() => getJson("/qa/examples", { limit: 120 }), []);
  const communities = useAsync<Communities>(() => getJson("/communities", { level: "final", limit: 24 }), []);

  const nav = [
    { id: "overview" as Page, label: "能力总览", icon: LayoutDashboard },
    { id: "explore" as Page, label: "多跳关联检索", icon: Network },
    { id: "explicit" as Page, label: "关键人物发现", icon: DatabaseZap },
    { id: "powertopology" as Page, label: "电网关键节点", icon: Zap },
    { id: "answers" as Page, label: "链路穿透验证", icon: FileQuestion },
    { id: "communities" as Page, label: "核心团体识别", icon: Layers3 }
  ];

  return (
    <main className="appShell">
      <aside className="navRail">
        <div className="brand">
          <div className="brandMark">
            <GitBranch size={22} />
          </div>
          <div>
            <strong>图谱系统</strong>
          </div>
        </div>
        <nav>
          {nav.map((item) => {
            const Icon = item.icon;
            return (
              <button key={item.id} className={page === item.id ? "active" : ""} onClick={() => setPage(item.id)}>
                <Icon size={18} />
                <span>{item.label}</span>
              </button>
            );
          })}
        </nav>
      </aside>

      <section className="contentArea">
        {page === "overview" ? <OverviewPage overview={overview} /> : null}
        {page === "explore" ? <ExplorePage initialEntity={exploreEntity} /> : null}
        {page === "explicit" ? <ExplicitNodePage /> : null}
        {page === "powertopology" ? <PowerTopologyPage /> : null}
        {page === "answers" ? <AnswersPage qa={qa} /> : null}
        {page === "communities" ? (
          <CommunitiesPage
            communities={communities}
            onExploreNode={(nodeId) => {
              setExploreEntity(nodeId);
              setPage("explore");
            }}
          />
        ) : null}
      </section>
    </main>
  );
}

createRoot(document.getElementById("root")!).render(<App />);
