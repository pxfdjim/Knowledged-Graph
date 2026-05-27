import React, { useEffect, useMemo, useRef, useState } from "react";
import { createRoot } from "react-dom/client";
import cytoscape from "cytoscape";
import * as echarts from "echarts/core";
import { EffectScatterChart, HeatmapChart, LinesChart, ScatterChart } from "echarts/charts";
import { GeoComponent, TooltipComponent, VisualMapComponent } from "echarts/components";
import { CanvasRenderer } from "echarts/renderers";
import DeckGL from "@deck.gl/react";
import { PathLayer, ScatterplotLayer } from "@deck.gl/layers";
import { Map as MapLibreMap } from "react-map-gl/maplibre";
import "maplibre-gl/dist/maplibre-gl.css";
import {
  AlertTriangle,
  CircleDot,
  DatabaseZap,
  FileQuestion,
  GitBranch,
  History,
  Layers3,
  LayoutDashboard,
  LoaderCircle,
  Network,
  Search,
  SlidersHorizontal,
  Waypoints,
  Zap,
  Send,
  RefreshCw,
  Play
} from "lucide-react";
import chinaGeoJson from "./assets/china-100000-full.json";
import "./styles.css";

echarts.use([GeoComponent, TooltipComponent, VisualMapComponent, LinesChart, ScatterChart, EffectScatterChart, HeatmapChart, CanvasRenderer]);

const API_BASE =
  import.meta.env.VITE_API_BASE ?? `${window.location.protocol}//${window.location.hostname}:8082/api`;

type Page = "overview" | "explore" | "explicit" | "answers" | "history" | "communities" | "powertopology";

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

const POWER_MAP_STYLE = {
  version: 8,
  sources: {
    "gaode-road": {
      type: "raster",
      tiles: [
        "https://webrd01.is.autonavi.com/appmaptile?lang=zh_cn&size=1&scale=1&style=8&x={x}&y={y}&z={z}",
        "https://webrd02.is.autonavi.com/appmaptile?lang=zh_cn&size=1&scale=1&style=8&x={x}&y={y}&z={z}",
        "https://webrd03.is.autonavi.com/appmaptile?lang=zh_cn&size=1&scale=1&style=8&x={x}&y={y}&z={z}",
        "https://webrd04.is.autonavi.com/appmaptile?lang=zh_cn&size=1&scale=1&style=8&x={x}&y={y}&z={z}"
      ],
      tileSize: 256
    }
  },
  layers: [
    {
      id: "gaode-road",
      type: "raster",
      source: "gaode-road",
      minzoom: 0,
      maxzoom: 18
    }
  ]
};

const POWER_ASIA_VIEW = {
  minLon: 60,
  maxLon: 150,
  minLat: -10,
  maxLat: 60
};

function clampPowerAsiaViewState<T extends { longitude: number; latitude: number; zoom: number }>(viewState: T): T {
  return {
    ...viewState,
    longitude: Math.min(POWER_ASIA_VIEW.maxLon, Math.max(POWER_ASIA_VIEW.minLon, viewState.longitude)),
    latitude: Math.min(POWER_ASIA_VIEW.maxLat, Math.max(POWER_ASIA_VIEW.minLat, viewState.latitude)),
    zoom: Math.min(9.5, Math.max(2.65, viewState.zoom))
  };
}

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
  properties: Record<string, string | number | boolean | null>;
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
  source_file?: string;
  line?: number;
  question: string;
  answer?: string;
  reasoningChains?: unknown;
  reasoning_chains?: unknown;
};

type QaHistoryItem = {
  id?: number;
  question: string;
  answer: string;
  datasetType?: string;
  createTime?: string;
};

type ReasoningStep = [string, string, string];
type ReasoningChain = ReasoningStep[];

type QaAnswer = {
  matched: boolean;
  exact?: boolean;
  score?: number;
  reason?: string;
  question?: string;
  answer?: string;
  reasoning?: string;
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
  nodes: { id: string; name?: string; type: string; degree?: number; score?: number; voltage_kv?: number }[];
  edges?: GraphEdge[];
  returned_node_count?: number;
  returned_edge_count?: number;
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
  explicit_final_importance_score?: number;
  legacy_final_importance_score?: number;
  connectivity_pca_score?: number;
  delivery_rank?: number;
  ranking_scope?: string;
  base_final_importance_score?: number;
  llm_score?: number;
  blended_score?: number;
  llm_confidence?: number;
  national_core_flag?: number;
  key_node_type?: string;
  decision_basis?: string;
  web_evidence_score?: number;
  web_evidence_confidence?: number;
  structure_support_score?: number;
  critical_role_tags?: string;
  llm_rationale?: string;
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
  explicit_final_importance_score?: number;
  blended_score?: number;
  delivery_rank?: number;
  key_node_type?: string;
  llm_rationale?: string;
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
  voltage_kv?: number;
  length_m?: number;
  geometry?: string;
};

type PtGeoMapResult = {
  bounds: { min_lon: number; max_lon: number; min_lat: number; max_lat: number };
  nodes: PtGeoNode[];
  edges: PtGeoEdge[];
  total_nodes_in_view?: number;
  returned_nodes?: number;
  returned_edges?: number;
  node_limit?: number;
  edge_limit?: number;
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
  const propertyType = entity?.properties?.type;
  const type = typeof propertyType === "string" ? propertyType : entity?.types?.[0] ?? "unknown";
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
    substation: "变电站",
    power_plant: "电厂",
    switching_station: "开关站",
    line_endpoint: "线路端点",
    default: "其他"
  };
  return labels[tone] ?? tone;
}

function toneColor(tone: string) {
  const colors: Record<string, string> = {
    person: "#2563eb",
    org: "#0f766e",
    event: "#ea580c",
    topic: "#7c3aed",
    email: "#0891b2",
    location: "#16a34a",
    substation: "#0284c7",
    power_plant: "#d97706",
    switching_station: "#9333ea",
    line_endpoint: "#475569",
    default: "#64748b"
  };
  return colors[tone] ?? colors.default;
}

function toneFillColor(tone: string) {
  const colors: Record<string, string> = {
    person: "#dbeafe",
    org: "#ccfbf1",
    event: "#ffedd5",
    topic: "#ede9fe",
    email: "#cffafe",
    location: "#dcfce7",
    substation: "#e0f2fe",
    power_plant: "#fef3c7",
    switching_station: "#f3e8ff",
    line_endpoint: "#e2e8f0",
    default: "#f1f5f9"
  };
  return colors[tone] ?? colors.default;
}

function stablePaletteColor(seed: string, palette: string[]) {
  let hash = 0;
  for (let i = 0; i < seed.length; i += 1) {
    hash = (hash * 31 + seed.charCodeAt(i)) >>> 0;
  }
  return palette[hash % palette.length];
}

function datasetFillColor(dataset: string, tone: string, id: string) {
  const hillary: Record<string, string> = {
    email: "#cffafe",
    person: "#dbeafe",
    org: "#ccfbf1",
    topic: "#fef9c3",
    event: "#ffedd5",
    location: "#dcfce7",
    default: "#f1f5f9"
  };
  const ep: Record<string, string> = {
    person: "#ffe4e6",
    org: "#fef3c7",
    location: "#d1fae5",
    email: "#e0f2fe",
    event: "#f3e8ff",
    topic: "#ffedd5",
    default: "#f8fafc"
  };
  const fallbackPalette = dataset === "ep"
    ? ["#ffe4e6", "#fef3c7", "#d1fae5", "#e0f2fe", "#f3e8ff", "#ffedd5"]
    : ["#dbeafe", "#ccfbf1", "#fef9c3", "#ede9fe", "#cffafe", "#dcfce7"];
  const palette = dataset === "ep" ? ep : dataset === "hillary" ? hillary : null;
  if (!palette) return toneFillColor(tone);
  return palette[tone] ?? stablePaletteColor(id, fallbackPalette);
}

function entityFillColor(entity: Entity, tone: string) {
  const dataset = String(entity.properties?.dataset ?? entity.properties?.["数据集"] ?? "").toLowerCase();
  const voltage = Number(entity.properties?.["电压等级(kV)"] ?? entity.properties?.voltage_kv ?? 0);
  if (Number.isFinite(voltage) && voltage > 0) return ptVoltageFillColor(voltage);
  if (dataset.includes("ep")) return datasetFillColor("ep", tone, entity.id);
  if (dataset.includes("hillary") || dataset.includes("希拉里")) return datasetFillColor("hillary", tone, entity.id);
  return toneFillColor(tone);
}

function nodeTone(type?: string | null) {
  const normalized = (type || "unknown").toLowerCase();
  if (normalized.includes("substation")) return "substation";
  if (normalized.includes("power_plant") || normalized.includes("power plant")) return "power_plant";
  if (normalized.includes("switching_station") || normalized.includes("switching station")) return "switching_station";
  if (normalized.includes("line_endpoint") || normalized.includes("line endpoint")) return "line_endpoint";
  if (normalized.includes("person")) return "person";
  if (normalized.includes("organization") || normalized.includes("org")) return "org";
  if (normalized.includes("event")) return "event";
  if (normalized.includes("topic")) return "topic";
  if (normalized.includes("email") || normalized.includes("emai")) return "email";
  if (normalized.includes("location")) return "location";
  return "default";
}

function entityTypeLabel(type?: string | null) {
  const normalized = (type || "unknown").toLowerCase();
  const labels: Record<string, string> = {
    powernode: "电力节点",
    substation: "变电站",
    power_plant: "电厂",
    switching_station: "开关站",
    line_endpoint: "线路端点",
    basenode: "基础节点",
    person: "人物",
    organization: "组织",
    org: "组织",
    event: "事件",
    topic: "主题",
    email: "邮件",
    emai: "邮件",
    thread: "线程",
    time: "时间",
    task: "任务",
    location: "地点",
    unknown: "未知"
  };
  return labels[normalized] ?? type ?? "未知";
}

function entityLabel(entity: Partial<Entity> & { name?: string | null }) {
  return entity.label || entity.name || entity.id || "未知实体";
}

function entityPrimaryType(entity: Partial<Entity> & { type?: string | null }) {
  return entity.types?.[0] || entity.type || "unknown";
}

function datasetLabel(dataset: string) {
  if (dataset === "power") return "电力数据";
  if (dataset === "hillary") return "希拉里邮件";
  if (dataset === "ep") return "爱泼斯坦关系";
  return dataset;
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
    Peak_Time: "高峰时间",
    lng: "经度",
    lat: "纬度",
    location: "地理坐标",
    province: "省份",
    city: "城市",
    district: "区县",
    voltage_kv: "电压等级(kV)",
    importance_score: "重要性评分",
    final_importance_score: "综合关键性",
    topology_core_score: "拓扑核心性",
    boundary_gateway_score: "跨社团联络性",
    voltage_hub_score: "高压枢纽性",
    source_access_score: "电源接入性",
    betweenness_score: "桥梁性"
  };
  return labels[normalized] ?? labels[key] ?? key.replaceAll("_", " ");
}

function propertyValueLabel(key: string, value: unknown) {
  const text = value == null ? "" : typeof value === "object" ? JSON.stringify(value) : String(value);
  if (key.toLowerCase() === "type") return entityTypeLabel(text);
  return text;
}

function rankingLabel(key: string) {
  const labels: Record<string, string> = {
    matrix_pgtspr_top: "综合排名 (Matrix Rank)",
    projection_prior_top: "投影先验 (Projection Prior)",
    teleport_prior_top: "跳转先验 (Teleport Prior)"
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
  const c: Record<string, string> = { substation: "#0284c7", power_plant: "#d97706", switching_station: "#7c3aed", line_endpoint: "#475569" };
  return c[t] ?? "#64748b";
}
function ptVoltageColor(kv: string | number) {
  const v = typeof kv === "string" ? parseFloat(kv) : kv;
  if (!Number.isFinite(v) || v === 0) return "#64748b";
  if (v >= 1000) return "#dc2626";
  if (v >= 750) return "#ea580c";
  if (v >= 500) return "#d97706";
  if (v >= 220) return "#0284c7";
  if (v >= 110) return "#0f766e";
  return "#64748b";
}

function ptVoltageFillColor(kv: string | number) {
  const v = typeof kv === "string" ? parseFloat(kv) : kv;
  if (!Number.isFinite(v) || v === 0) return "#e2e8f0";
  if (v >= 1000) return "#fee2e2";
  if (v >= 750) return "#ede9fe";
  if (v >= 500) return "#fef3c7";
  if (v >= 220) return "#dbeafe";
  if (v >= 110) return "#dcfce7";
  return "#f1f5f9";
}

function ptVoltageBandLabel(kv: number) {
  if (!Number.isFinite(kv) || kv <= 0) return "未知";
  if (kv >= 1000) return "1000kV+";
  if (kv >= 750) return "750kV+";
  if (kv >= 500) return "500kV+";
  if (kv >= 220) return "220kV+";
  if (kv >= 110) return "110kV+";
  return "110kV以下";
}

function hexToRgba(hex: string, alpha = 255): [number, number, number, number] {
  const normalized = hex.replace("#", "");
  if (!/^[0-9a-fA-F]{6}$/.test(normalized)) return [100, 116, 139, alpha];
  return [
    parseInt(normalized.slice(0, 2), 16),
    parseInt(normalized.slice(2, 4), 16),
    parseInt(normalized.slice(4, 6), 16),
    alpha
  ];
}

function normalizeLinePath(value: unknown): [number, number][] {
  if (!Array.isArray(value)) return [];
  const coords = value as unknown[];
  if (coords.length >= 2 && coords.every((point) => Array.isArray(point) && point.length >= 2 && typeof point[0] === "number" && typeof point[1] === "number")) {
    return (coords as number[][])
      .map((point) => [point[0], point[1]] as [number, number])
      .filter(([lon, lat]) => Number.isFinite(lon) && Number.isFinite(lat));
  }
  return coords.flatMap((item) => normalizeLinePath(item));
}

function edgePath(edge: PtGeoEdge): [number, number][] {
  if (edge.geometry) {
    try {
      const parsed = JSON.parse(edge.geometry) as { type?: string; coordinates?: unknown };
      const path = normalizeLinePath(parsed.coordinates);
      if (path.length >= 2) return path;
    } catch {
      // Fall back to endpoint geometry below.
    }
  }
  return [
    [edge.source_lon, edge.source_lat],
    [edge.target_lon, edge.target_lat]
  ];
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
    importance_score: item.importance_score,
    explicit_final_importance_score: item.explicit_final_importance_score,
    blended_score: item.blended_score,
    delivery_rank: item.delivery_rank,
    key_node_type: item.key_node_type,
    llm_rationale: item.llm_rationale,
    importance: item
  };
}

// Function to parse the raw JSON string from SQLite back into structured JSON
function parseRawReasoning(raw: string | undefined): any[] {
  if (!raw) return [];
  try {
    return JSON.parse(raw);
  } catch (e) {
    return [];
  }
}

function parseReasoningValue(value: unknown) {
  if (typeof value === "string") return parseRawReasoning(value);
  return value;
}

function qaReasoningChains(item: QaExample) {
  return normalizeReasoningChains(parseReasoningValue(item.reasoningChains ?? item.reasoning_chains));
}

function hasUsefulQaAnswer(item: QaExample) {
  const answer = (item.answer ?? "").trim().toLowerCase();
  return Boolean(answer)
    && !answer.includes("{none}")
    && answer !== "none"
    && !answer.includes("there is no information");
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

function LoadingBlock({ label = "正在读取数据" }: { label?: string }) {
  return (
    <div className="quietBlock">
      <LoaderCircle className="spin" size={24} />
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

function SystemStatus() {
  return (
    <div className="systemStatus" aria-label="系统运行状态">
      <span><CircleDot size={12} /> Neo4j 7475/7688</span>
      <span><CircleDot size={12} /> SQLite db.sqlite</span>
      <span><CircleDot size={12} /> API 8082</span>
    </div>
  );
}

function highlightCytoscapeNeighborhood(cy: cytoscape.Core, nodeId: string | null, failedNodes?: Set<string>) {
  cy.elements().removeClass("faded highlighted selected alertNode");
  if (!nodeId) return;
  const node = cy.getElementById(nodeId);
  if (!node.length) return;
  const neighborhood = node.closedNeighborhood();
  cy.elements().not(neighborhood).addClass("faded");
  neighborhood.addClass("highlighted");
  node.addClass("selected");
  
  if (failedNodes) {
    failedNodes.forEach(fId => {
      cy.getElementById(fId).addClass("alertNode");
    });
  }
}

function focusCytoscapeNode(cy: cytoscape.Core, nodeId: string | null, compact = false) {
  if (!nodeId) return;
  const node = cy.getElementById(nodeId);
  if (!node.length) return;
  const targetZoom = Math.min(cy.maxZoom(), Math.max(cy.zoom(), compact ? 0.96 : 0.88));
  cy.stop();
  cy.animate(
    {
      center: { eles: node },
      zoom: targetZoom
    },
    { duration: 260 }
  );
}

function focusCytoscapeNeighborhood(cy: cytoscape.Core, nodeId: string | null, padding = 110) {
  if (!nodeId) return;
  const node = cy.getElementById(nodeId);
  if (!node.length) return;
  const neighborhood = node.closedNeighborhood();
  cy.stop();
  cy.animate(
    {
      fit: { eles: neighborhood, padding }
    },
    { duration: 260 }
  );
}

function focusCytoscapeNeighborhoodBounded(cy: cytoscape.Core, nodeId: string | null, padding = 104, maxZoom = 1.62) {
  if (!nodeId) return;
  const node = cy.getElementById(nodeId);
  if (!node.length) return;
  const neighborhood = node.closedNeighborhood();
  const neighborCount = neighborhood.nodes().length;
  const targetZoom = neighborCount <= 7 ? 1.52 : neighborCount <= 16 ? 1.34 : 1.16;
  cy.stop();
  cy.resize();
  cy.fit(neighborhood, padding);
  const nextZoom = Math.min(maxZoom, Math.max(cy.zoom(), targetZoom));
  cy.zoom({ level: nextZoom, position: node.position() });
  cy.center(neighborhood);
}

function focusCytoscapeFailure(cy: cytoscape.Core, nodeId: string | null) {
  if (!nodeId) return;
  const node = cy.getElementById(nodeId);
  if (!node.length) return;
  const riskScope = node.closedNeighborhood();
  const neighborCount = riskScope.nodes().length;
  const targetZoom = neighborCount <= 12 ? 1.72 : neighborCount <= 28 ? 1.48 : 1.25;
  cy.stop();
  cy.resize();
  cy.fit(riskScope, 78);
  cy.zoom({ level: Math.min(cy.maxZoom(), Math.max(cy.zoom(), targetZoom)), position: node.position() });
  cy.center(riskScope);
}

function fitCytoscapeGraph(cy: cytoscape.Core, padding = 76) {
  cy.stop();
  cy.animate(
    {
      fit: { eles: cy.elements(), padding }
    },
    { duration: 260 }
  );
}

function EvidenceMap({
  graph,
  selectedId,
  onSelect,
  layoutName = "cose",
  compact = false,
  highlightRootByDefault = true
}: {
  graph: Subgraph | null;
  selectedId: string | null;
  onSelect: (entity: Entity) => void;
  layoutName?: string;
  compact?: boolean;
  highlightRootByDefault?: boolean;
}) {
  const containerRef = useRef<HTMLDivElement | null>(null);
  const cyRef = useRef<cytoscape.Core | null>(null);
  const [renderError, setRenderError] = useState<string | null>(null);
  const nodesById = useMemo(() => new Map((graph?.nodes ?? []).map((node) => [node.id, node])), [graph]);
  const visibleEdges = useMemo(() => {
    const nodeIds = new Set((graph?.nodes ?? []).map((node) => node.id));
    return (graph?.edges ?? []).filter((edge) => nodeIds.has(edge.source) && nodeIds.has(edge.target));
  }, [graph]);
  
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
        .slice(0, compact ? 18 : 30)
        .map((node) => node.id)
    );
    if (graph?.root) ids.add(graph.root);
    return ids;
  }, [graph, compact]);

  useEffect(() => {
    if (!containerRef.current || !graph?.nodes.length) return;

    cyRef.current?.destroy();
    setRenderError(null);
    const maxDegree = Math.max(1, ...graph.nodes.map((node) => node.degree));
    const elements: cytoscape.ElementDefinition[] = [
      ...graph.nodes.map((node) => {
        const tone = entityTone(node);
        const isRoot = node.id === graph.root;
        const minSize = compact ? 16 : 26;
        const maxSize = compact ? 34 : 78;
        const rootSize = compact ? 42 : 96;
        const size = isRoot ? rootSize : Math.max(minSize, Math.min(maxSize, minSize + (Math.sqrt(node.degree) / Math.sqrt(maxDegree)) * (maxSize - minSize)));
        const label = node.label.length > 28 ? `${node.label.slice(0, 27)}...` : node.label;
        const labelWidth = `${Math.max(30, Math.min(compact ? 58 : 110, size * 1.08))}px`;
        const fontSize = isRoot ? (compact ? 9 : 19) : Math.max(compact ? 6.5 : 8, Math.min(compact ? 8.5 : 12.5, size / 6.6));
        const selectedSize = Math.min(compact ? 82 : 160, Math.max(size * 2.1, compact ? 46 : 72));
        const selectedFontSize = Math.min(compact ? 12 : 18, Math.max(fontSize * 1.5, compact ? 9 : 12));
        return {
          data: {
            id: node.id,
            label,
            displayLabel: labelIds.has(node.id) ? label : "",
            color: toneColor(tone),
            fillColor: entityFillColor(node, tone),
            labelWidth,
            fontSize,
            selectedSize,
            selectedFontSize,
            typeLabel: entityTypeLabel(entityPrimaryType(node)),
            degree: node.degree,
            size
          },
          classes: `${tone} ${isRoot ? "root" : ""}`
        };
      }),
      ...visibleEdges.map((edge, index) => ({
        data: {
          id: `${edge.source}__${edge.target}__${index}`,
          source: edge.source,
          target: edge.target,
          label: edge.relation.replace(" [reverse]", ""),
          displayLabel: ""
        }
      }))
    ];

    let cy: cytoscape.Core;
    try {
      cy = cytoscape({
        container: containerRef.current,
        elements,
        boxSelectionEnabled: false,
        autoungrabify: false,
        wheelSensitivity: 0.16,
        minZoom: compact ? 0.18 : 0.28,
        maxZoom: compact ? 1.35 : 3.0,
        style: [
          {
            selector: "node",
            style: {
              "background-color": "data(fillColor)",
              width: "data(size)",
              height: "data(size)",
              label: "data(displayLabel)",
              color: "#111827",
              "font-size": "data(fontSize)",
              "font-weight": 700,
              "text-valign": "center",
              "text-halign": "center",
              "text-margin-y": 0,
              "text-wrap": "wrap",
              "text-max-width": "data(labelWidth)",
              "text-background-opacity": 0,
              "text-outline-width": 0,
              "border-width": compact ? 1 : 1.45,
              "border-color": "rgba(15,23,42,0.34)",
              "background-opacity": 0.92,
              "overlay-padding": 7
            }
          },
          {
            selector: "node.root",
            style: {
              "border-width": compact ? 1.8 : 2.4,
              "border-color": "rgba(15,23,42,0.46)",
              "font-weight": 800
            }
          },
          {
            selector: "edge",
            style: {
              width: compact ? 0.58 : 0.78,
              "curve-style": "bezier",
              "control-point-step-size": 34,
              "target-arrow-shape": "triangle",
              "arrow-scale": 0.46,
              "line-color": "rgba(15,23,42,0.18)",
              "target-arrow-color": "rgba(15,23,42,0.18)",
              opacity: 0.54,
              label: "data(displayLabel)",
              color: "#475569",
              "font-size": 8,
              "text-background-color": "#ffffff",
              "text-background-opacity": 0.85,
              "text-background-padding": "3px",
              "text-rotation": "autorotate"
            }
          },
          {
            selector: ".faded",
            style: {
              opacity: 0.18,
              label: ""
            }
          },
          {
            selector: "edge.highlighted",
            style: {
              width: 1.45,
              opacity: 0.72,
              "line-color": "rgba(15,23,42,0.34)",
              "target-arrow-color": "rgba(15,23,42,0.34)",
              "arrow-scale": 0.62
            }
          },
          {
            selector: "node.highlighted",
            style: {
              opacity: 1,
              "border-color": "rgba(15,23,42,0.48)",
              "border-width": compact ? 1.6 : 2.2,
              label: "data(displayLabel)"
            }
          },
          {
            selector: "node.selected",
            style: {
              "border-color": "rgba(15,23,42,0.62)",
              "border-width": compact ? 2.2 : 3.2,
              width: "data(selectedSize)",
              height: "data(selectedSize)",
              "font-size": "data(selectedFontSize)",
              label: "data(label)"
            }
          }
        ],
        layout: {
          name: layoutName as any,
          animate: false,
          animationDuration: 420,
          fit: true,
          padding: compact ? 34 : 30,
          nodeRepulsion: compact ? 7400 : 11800,
          idealEdgeLength: compact ? 94 : 132,
          edgeElasticity: 92,
          nestingFactor: 1.15,
          gravity: 0.18,
          numIter: 1000,
          randomize: true
        }
      });
    } catch (err) {
      setRenderError(err instanceof Error ? err.message : String(err));
      return;
    }

    cy.on("tap", "node", (event) => {
      const nodeId = event.target.id();
      const entity = nodesById.get(nodeId);
      if (entity) onSelect(entity);
      highlightCytoscapeNeighborhood(cy, nodeId);
      focusCytoscapeNode(cy, nodeId, compact);
    });
    cy.on("tap", (event) => {
      if (event.target === cy) highlightCytoscapeNeighborhood(cy, null);
    });
    cyRef.current = cy;
    const initialSelectedId = selectedId ?? (highlightRootByDefault ? graph.root : null);
    highlightCytoscapeNeighborhood(cy, initialSelectedId);
    const resizeTimer = window.setTimeout(() => {
      if (cyRef.current !== cy) return;
      cy.resize();
      cy.fit(undefined, 24);
      if (selectedId) {
        focusCytoscapeNode(cy, selectedId, compact);
      } else {
        cy.center();
      }
    }, 80);

    return () => {
      window.clearTimeout(resizeTimer);
      cy.destroy();
      if (cyRef.current === cy) cyRef.current = null;
    };
  }, [graph, visibleEdges, labelIds, nodesById, layoutName, highlightRootByDefault, compact, selectedId]);

  useEffect(() => {
    if (!cyRef.current) return;
    const activeId = selectedId ?? (highlightRootByDefault ? graph?.root ?? null : null);
    highlightCytoscapeNeighborhood(cyRef.current, activeId);
    if (selectedId) focusCytoscapeNode(cyRef.current, selectedId, compact);
  }, [selectedId, graph?.root, highlightRootByDefault, compact]);

  if (!graph) return <LoadingBlock label="正在绘制图谱" />;
  if (!graph.nodes.length) return <div className="quietBlock">没有可展示的局部关系</div>;

  return (
    <div className="mapShell">
      <div className="mapLegend">
        {Object.entries(typeCounts)
          .sort((a, b) => b[1] - a[1])
          .map(([tone, count]) => (
          <span key={tone}>
            <i className={`dot ${tone}`} />
            {toneLabel(tone)}
            <b>{count}</b>
          </span>
        ))}
      </div>
      {renderError ? <div className="mapRenderNotice">图谱渲染失败：{renderError}</div> : null}
      <div ref={containerRef} className="cyCanvas" />
    </div>
  );
}

function EntityDetail({
  entity,
  onExploreCenter,
  onSetSource,
  onSetTarget
}: {
  entity: Entity | null;
  onExploreCenter?: (id: string) => void;
  onSetSource?: (id: string) => void;
  onSetTarget?: (id: string) => void;
}) {
  if (!entity) {
    return (
      <div className="panel detailCard">
        <div className="quietBlock">
          <CircleDot size={20} />
          <span>选择一个实体后查看属性</span>
        </div>
      </div>
    );
  }

  const entries = Object.entries(entity.properties ?? {});
  const typeLabel = entity.types?.length
    ? entity.types.map((type) => entityTypeLabel(type)).join(" / ")
    : entityTypeLabel(entityPrimaryType(entity));
  return (
    <article className="panel detailCard">
      <div className="detailHead">
        <div>
          <span>当前选中实体</span>
          <h3>{entityLabel(entity)}</h3>
        </div>
        <span className={`badge ${entityTone(entity)}`}>
          {typeLabel}
        </span>
      </div>
      <div className="degreeLine" style={{ margin: "12px 0", color: "var(--primary)", display: "flex", gap: "8px", alignItems: "center" }}>
        <Waypoints size={16} />
        <span style={{ fontSize: "14px", fontWeight: "600" }}>{entity.degree.toLocaleString()} 条关联关系</span>
      </div>
      <div className="properties">
        {entries.map(([key, value]) => (
          <div key={key} className="propRow">
            <label>{propertyLabel(key)}</label>
            <span>{propertyValueLabel(key, value)}</span>
          </div>
        ))}
      </div>
      <div className="detailActions">
        {onExploreCenter && (
          <button className="primary" style={{ gridColumn: "span 2", background: "var(--primary)", color: "#fff" }} onClick={() => onExploreCenter(entity.id)}>
            <RefreshCw size={14} /> 设为图中心
          </button>
        )}
        {onSetSource && (
          <button onClick={() => onSetSource(entity.id)}>设为起点</button>
        )}
        {onSetTarget && (
          <button onClick={() => onSetTarget(entity.id)}>设为终点</button>
        )}
      </div>
    </article>
  );
}

function DatasetGraphPreview({ dataset, onOpenExplore }: { dataset: string; onOpenExplore: (entityId: string) => void }) {
  const featured = useAsync<Entity[]>(() => getJson("/entities/search", { dataset, limit: 8 }), [dataset]);
  const [root, setRoot] = useState("");
  const [selected, setSelected] = useState<Entity | null>(null);

  useEffect(() => {
    const first = featured.data?.[0];
    setRoot(first?.id ?? "");
    setSelected(null);
  }, [featured.data, dataset]);

  const subgraph = useAsync<Subgraph>(
    () => root ? getJson("/graph/subgraph", { entity: root, dataset, depth: 1, limit: 80 }) : Promise.resolve({ root: "", found: true, nodes: [], edges: [] }),
    [root, dataset]
  );

  useEffect(() => {
    if (subgraph.data?.nodes.length) {
      setSelected(subgraph.data.nodes.find((node) => node.id === root) ?? subgraph.data.nodes[0]);
    }
  }, [subgraph.data, root]);

  return (
    <article className="panel panelWide datasetPreview">
      <div className="tableTitle">
        <div>
          <span>当前数据集网络</span>
          <h2>{datasetLabel(dataset)}：带属性的关系图谱</h2>
        </div>
        <button className="primary" onClick={() => root && onOpenExplore(root)} disabled={!root}>
          <Network size={15} /> 打开完整拓扑
        </button>
      </div>
      <div className="previewLayout">
          <div className="previewSeeds">
          {(featured.data ?? []).map((entity, index) => (
            <button key={`${entity.id}-${index}`} className={entity.id === root ? "entityRow active" : "entityRow"} onClick={() => setRoot(entity.id)}>
              <span>{entityLabel(entity)}</span>
              <b>{entity.degree}</b>
            </button>
          ))}
        </div>
        <EvidenceMap graph={subgraph.data} selectedId={selected?.id ?? null} onSelect={setSelected} layoutName="cose" compact />
        <EntityDetail entity={selected} onExploreCenter={(id) => onOpenExplore(id)} />
      </div>
    </article>
  );
}

function OverviewPage({ overview, dataset, onOpenExplore }: { overview: ReturnType<typeof useAsync<Overview>>; dataset: string; onOpenExplore: (entityId: string) => void }) {
  const data = overview.data;
  const entityTypes = Object.entries(data?.entity_types ?? {}).slice(0, 9);
  const relations = Object.entries(data?.relation_types ?? {}).slice(0, 8);

  return (
    <section className="page">
      {overview.error ? <ErrorBlock message={overview.error} /> : null}
      {!data ? (
        <LoadingBlock label="正在汇总图谱统计数据..." />
      ) : (
        <>
          <div className="moduleStrip">
            {[
              ["数据集", dataset === "power" ? "电力GIS/拓扑" : dataset === "hillary" ? "希拉里邮件" : "爱泼斯坦关系"],
              ["图数据库", "Neo4j 节点/关系/社团"],
              ["关系库", "SQLite 问答样例/历史"],
              ["接口层", "Spring Boot REST"],
              ["前端输出", "地图/拓扑/属性/问答"]
            ].map(([label, value]) => (
              <div key={label} className="moduleItem">
                <span>{label}</span>
                <strong>{value}</strong>
              </div>
            ))}
          </div>

          <div className="metricGrid">
            <div className={`metric ${dataset}`}>
              <span>节点总数</span>
              <strong>{data.node_count.toLocaleString()}</strong>
            </div>
            <div className={`metric ${dataset}`}>
              <span>关系总数</span>
              <strong>{data.edge_count.toLocaleString()}</strong>
            </div>
            <div className={`metric ${dataset}`}>
              <span>实体类型数</span>
              <strong>{Object.keys(data.entity_types).length}</strong>
            </div>
            <div className={`metric ${dataset}`}>
              <span>问答算例</span>
              <strong>{data.qa_example_count}</strong>
            </div>
          </div>

          <div className="overviewGrid">
            <DatasetGraphPreview dataset={dataset} onOpenExplore={onOpenExplore} />

            <article className={`panel ${dataset}`}>
              <h2>实体类型分布</h2>
              <div className="barList">
                {entityTypes.map(([type, count]) => (
                  <div key={type} className={`barRow ${dataset}`}>
                    <span>{entityTypeLabel(type)}</span>
                    <div className="barTrack">
                      <div className="barFill" style={{ width: `${Math.max(8, (count / Math.max(...entityTypes.map(([, n]) => n))) * 100)}%` }} />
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
                  <div key={relation} className={`barRow ${dataset}`}>
                    <span>{relation}</span>
                    <div className="barTrack">
                      <div className="barFill" style={{ width: `${Math.max(8, (count / Math.max(...relations.map(([, n]) => n))) * 100)}%` }} />
                    </div>
                    <b>{count.toLocaleString()}</b>
                  </div>
                ))}
              </div>
            </article>

            <article className="panel panelWide">
              <h2>图社团与划分层级</h2>
              <div className="metricGrid" style={{ gridTemplateColumns: "repeat(3, 1fr)", marginTop: "10px" }}>
                {Object.entries(data.community_levels).map(([level, item]) => (
                  <div key={level} className="metric" style={{ minHeight: "110px", borderTop: "2px solid var(--violet)" }}>
                    <span style={{ color: "var(--violet)" }}>层级: {level}</span>
                    <strong style={{ fontSize: "28px", marginTop: "8px" }}>{item.community_count.toLocaleString()} <span style={{ fontSize: "14px", fontWeight: "normal" }}>社区</span></strong>
                    <div style={{ fontSize: "11px", color: "var(--muted)", marginTop: "6px" }}>{item.assigned_node_count.toLocaleString()} 关联实体</div>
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

function ExplorePage({ initialEntity, dataset }: { initialEntity?: string | null; dataset: string }) {
  const [query, setQuery] = useState("");
  const [rootEntity, setRootEntity] = useState("");
  const [selectedEntity, setSelectedEntity] = useState<Entity | null>(null);
  const [depth, setDepth] = useState(2);
  const [layoutName, setLayoutName] = useState("cose");
  
  const [pathSource, setPathSource] = useState("");
  const [pathTarget, setPathTarget] = useState("");
  const [pathResult, setPathResult] = useState<PathResult | null>(null);
  const [pathLoading, setPathLoading] = useState(false);
  const [pathError, setPathError] = useState<string | null>(null);

  const [suggestions, setSuggestions] = useState<Entity[]>([]);
  const [showSuggestions, setShowSuggestions] = useState(false);

  useEffect(() => {
    if (initialEntity) {
      setQuery(initialEntity);
      setRootEntity(initialEntity);
      setSelectedEntity(null);
    }
  }, [initialEntity]);

  useEffect(() => {
    if (!initialEntity) {
      setQuery("");
      setRootEntity("");
      setSelectedEntity(null);
      setPathSource("");
      setPathTarget("");
      setPathResult(null);
    }
  }, [dataset]);

  // Suggestions search debounced
  useEffect(() => {
    if (query.trim().length < 2) {
      setSuggestions([]);
      return;
    }
    const delayDebounce = setTimeout(() => {
      getJson<Entity[]>("/entities/search", { q: query, dataset })
        .then((res) => setSuggestions(res))
        .catch(() => {});
    }, 250);
    return () => clearTimeout(delayDebounce);
  }, [query, dataset]);

  const featured = useAsync<Entity[]>(
    () => getJson("/entities/search", { dataset, q: query.trim() || undefined, limit: 16 }),
    [dataset, query]
  );

  const subgraph = useAsync<Subgraph>(
    () => {
      if (!rootEntity) return Promise.resolve({ root: "", found: true, nodes: [], edges: [] });
      return getJson("/graph/subgraph", { entity: rootEntity, dataset, depth, limit: 120 });
    },
    [rootEntity, dataset, depth]
  );

  useEffect(() => {
    const first = featured.data?.[0];
    if (first && !rootEntity) {
      setRootEntity(first.id);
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
      const result = await getJson<PathResult>("/graph/path", { dataset, source, target });
      setPathResult(result);
    } catch (err) {
      setPathError(err instanceof Error ? err.message : String(err));
    } finally {
      setPathLoading(false);
    }
  }

  return (
    <section className="page">
      <div className="exploreLayout">
        <aside className="panel exploreControls">
          <h2>搜索实体</h2>
          <div className="searchBox">
            <Search size={18} />
            <input
              value={query}
              onChange={(event) => {
                setQuery(event.target.value);
                setShowSuggestions(true);
              }}
              onFocus={() => setShowSuggestions(true)}
              onBlur={() => setTimeout(() => setShowSuggestions(false), 200)}
              placeholder="搜索实体，支持自动联想"
            />
            {showSuggestions && suggestions.length > 0 && (
              <div className="suggestionsPopup">
                {suggestions.map((item, index) => (
                  <button
                    key={`${item.id}-${index}`}
                    className="suggestionItem"
                    onClick={() => {
                      setQuery(entityLabel(item));
                      setRootEntity(item.id);
                      setShowSuggestions(false);
                    }}
                  >
                    <strong>{entityLabel(item)}</strong>
                    <span className="badge">{entityTypeLabel(entityPrimaryType(item))}</span>
                  </button>
                ))}
              </div>
            )}
          </div>

          <h2 style={{ marginTop: "12px" }}>热门核心实体</h2>
          <div className="resultList">
            {featured.loading ? <LoadingBlock label="读取中..." /> : null}
            {(featured.data ?? []).map((entity, index) => {
              const label = entityLabel(entity);
              const type = entityPrimaryType(entity);
              return (
              <button
                key={`${entity.id}-${index}`}
                className={entity.id === rootEntity ? "entityRow active" : "entityRow"}
                style={{
                  display: "flex", gap: "10px", width: "100%", padding: "10px 12px", border: "1px solid var(--line)", 
                  borderRadius: "8px", background: entity.id === rootEntity ? "var(--primary-soft)" : "#ffffff", marginBottom: "8px", textAlign: "left"
                }}
                onClick={() => {
                  setRootEntity(entity.id);
                  setQuery(label);
                }}
              >
                <span className={`dot ${nodeTone(type)}`} style={{ width: "8px", height: "8px", borderRadius: "50%", display: "inline-block", background: toneColor(nodeTone(type)) }} />
                <span style={{ flex: 1, fontSize: "13px", fontWeight: "600" }}>{label}</span>
                <span className="badge" style={{ fontSize: "10px", padding: "2px 6px" }}>{entityTypeLabel(type)}</span>
              </button>
            );
            })}
          </div>
        </aside>

        <div className="panel graphPanel">
          <div className="graphHeader" style={{ display: "flex", justifyContent: "space-between", alignItems: "center", borderBottom: "1px solid var(--line)", paddingBottom: "14px", marginBottom: "14px" }}>
            <div>
              <span>当前探索核心</span>
              <h2 style={{ margin: "4px 0 0", fontSize: "20px", fontWeight: "750" }}>{rootEntity ? (subgraph.data?.nodes.find(n => n.id === rootEntity)?.label ?? rootEntity) : "未选择"}</h2>
            </div>
            <div style={{ display: "flex", gap: "12px", flexWrap: "wrap", justifyContent: "flex-end" }}>
              <div className="depthControl" style={{ display: "flex", alignItems: "center", gap: "6px" }}>
                <span style={{ fontSize: "12px", color: "var(--muted)" }}>展开深度:</span>
                {[1, 2, 3].map((value) => (
                  <button
                    key={value}
                    style={{
                      width: "28px", height: "28px", borderRadius: "6px", fontSize: "12px", 
                      background: depth === value ? "var(--primary)" : "transparent",
                  color: depth === value ? "#fff" : "var(--text)",
                      border: "1px solid var(--line)"
                    }}
                    onClick={() => setDepth(value)}
                  >
                    {value}
                  </button>
                ))}
              </div>
              <div style={{ display: "flex", alignItems: "center", gap: "6px" }}>
                <span style={{ fontSize: "12px", color: "var(--muted)" }}>布局:</span>
                <select
                  value={layoutName}
                  onChange={(e) => setLayoutName(e.target.value)}
                  style={{ height: "28px", background: "#fff", border: "1px solid var(--line)", borderRadius: "6px", fontSize: "12px", padding: "0 6px" }}
                >
                  <option value="cose">cose</option>
                  <option value="circle">circle</option>
                  <option value="grid">grid</option>
                  <option value="concentric">concentric</option>
                </select>
              </div>
            </div>
          </div>
          
          {subgraph.error ? <ErrorBlock message={subgraph.error} /> : null}
          <div className="graphCanvasWrap">
            <EvidenceMap graph={subgraph.data} selectedId={selectedEntity?.id ?? null} onSelect={setSelectedEntity} layoutName={layoutName} />
          </div>

          <form className="pathFinder" style={{ borderTop: "1px solid var(--line)", paddingTop: "14px", marginTop: "14px" }} onSubmit={findPath}>
            <h4 style={{ margin: "0 0 10px", fontSize: "13px", color: "var(--muted)", textTransform: "uppercase" }}>实体关系路径检索</h4>
            <div className="pathFinderInputs" style={{ display: "flex", gap: "10px" }}>
              <input value={pathSource} onChange={(event) => setPathSource(event.target.value)} placeholder="起点 ID (留空默认以中心为起点)" />
              <input value={pathTarget} onChange={(event) => setPathTarget(event.target.value)} placeholder="终点 ID (如人物、组织名称)" />
              <button type="submit" style={{ background: "var(--primary)", color: "#fff", border: 0, padding: "0 18px", borderRadius: "8px", fontWeight: "600" }} disabled={pathLoading || !pathTarget.trim()}>
                {pathLoading ? "检索中" : "路径发现"}
              </button>
            </div>
            {pathError ? <ErrorBlock message={pathError} /> : null}
            {pathResult ? (
              <div className={pathResult.found ? "pathResult" : "pathResult empty"} style={{ marginTop: "10px", padding: "10px", background: "#f8fafc", borderRadius: "8px", border: "1px solid var(--line)" }}>
                {pathResult.found ? (
                  <div style={{ display: "flex", flexWrap: "wrap", alignItems: "center", gap: "8px", fontSize: "13px" }}>
                    {pathResult.path.map((edge, index) => (
                      <React.Fragment key={`${edge.source}-${edge.target}-${index}`}>
                        <span style={{ padding: "4px 8px", background: "var(--primary-soft)", border: "1px solid var(--primary)", borderRadius: "6px" }}>{edge.source}</span>
                        <b style={{ color: "var(--muted)", fontSize: "11px" }}>-- {edge.relation.replace(" [reverse]", "")} --&gt;</b>
                        {index === pathResult.path.length - 1 ? (
                          <span style={{ padding: "4px 8px", background: "var(--primary-soft)", border: "1px solid var(--primary)", borderRadius: "6px" }}>{edge.target}</span>
                        ) : null}
                      </React.Fragment>
                    ))}
                  </div>
                ) : (
                  <span style={{ fontSize: "13px", color: "var(--rose)" }}>{pathResult.reason === "source_or_target_not_found" ? "起点或终点在当前图谱中未被索引" : "未发现连通的可达路径"}</span>
                )}
              </div>
            ) : null}
          </form>
        </div>

        <EntityDetail
          entity={selectedEntity}
          onExploreCenter={(id) => {
            setRootEntity(id);
            setQuery(id);
          }}
          onSetSource={setPathSource}
          onSetTarget={setPathTarget}
        />
      </div>
    </section>
  );
}

function AnswersPage({ qa, dataset }: { qa: ReturnType<typeof useAsync<{ items: QaExample[] }>>; dataset: string }) {
  const [messages, setMessages] = useState<Array<{ sender: "user" | "assistant"; text: string; reasoning?: any }>>([
    { sender: "assistant", text: "您好！我是图谱大模型推理助手。请在上方输入问题，或从左侧选择带推理链的样例进行校验。" }
  ]);
  const [inputText, setInputText] = useState("");
  const [asking, setAsking] = useState(false);
  const items = qa.data?.items ?? [];
  const reasoningItems = useMemo(
    () => items.filter((item) => hasUsefulQaAnswer(item) && qaReasoningChains(item).length > 0),
    [items]
  );
  const [selectedExampleId, setSelectedExampleId] = useState<number | null>(null);
  const selectedExample = reasoningItems.find((item) => item.id === selectedExampleId) ?? reasoningItems[0] ?? null;

  // Reset messages when dataset changes
  useEffect(() => {
    setMessages([
      { sender: "assistant", text: `您好！已为您切换到 ${dataset === "power" ? "电力拓扑" : dataset === "hillary" ? "希拉里邮件" : "爱泼斯坦"} 知识图谱。请在上方输入问题。` }
    ]);
    setSelectedExampleId(null);
  }, [dataset]);

  useEffect(() => {
    if (!selectedExampleId && reasoningItems[0]) setSelectedExampleId(reasoningItems[0].id);
  }, [reasoningItems, selectedExampleId]);

  async function submitQuestion(qText: string) {
    if (!qText.trim()) return;
    setMessages(prev => [...prev, { sender: "user", text: qText }]);
    setInputText("");
    setAsking(true);
    
    // Simulating assistant bubble
    try {
      const res = await getJson<QaAnswer>("/qa/ask", { question: qText, dataset });
      if (res.matched) {
        setMessages(prev => [...prev, {
          sender: "assistant",
          text: res.answer ?? "未获得有效回答",
          reasoning: parseRawReasoning(res.reasoning)
        }]);
      } else {
        setMessages(prev => [...prev, {
          sender: "assistant",
          text: "对不起，我暂时没有在知识图谱及 ToG 历史库中找到相关问题的最佳匹配。请尝试提问类似左侧的问题样例。"
        }]);
      }
    } catch (err) {
      setMessages(prev => [...prev, {
        sender: "assistant",
        text: `请求出错: ${err instanceof Error ? err.message : String(err)}`
      }]);
    } finally {
      setAsking(false);
    }
  }

  function showExampleAnswer(item: QaExample) {
    const answer = (item.answer ?? "").trim();
    const reasoning = qaReasoningChains(item);
    setMessages(prev => [
      ...prev,
      { sender: "user", text: item.question },
      {
        sender: "assistant",
        text: answer || "该样例没有有效回答",
        reasoning
      }
    ]);
    setInputText("");
  }

  return (
    <section className="page">
      <div className="qaWorkbench">
        <aside className="panel" style={{ display: "flex", flexDirection: "column", gap: "14px" }}>
          <h2>推理校验样例</h2>
          <div className="qaExamplePicker">
            {qa.loading ? <LoadingBlock label="读取样例中..." /> : null}
            {!qa.loading && reasoningItems.length ? (
              <>
                <label htmlFor="qa-example-select">选择带推理链的问题</label>
                <select
                  id="qa-example-select"
                  value={selectedExample?.id ?? ""}
                  onChange={(event) => {
                    const nextId = Number(event.target.value);
                    const next = reasoningItems.find((item) => item.id === nextId);
                    setSelectedExampleId(nextId);
                    if (next) setInputText(next.question);
                  }}
                >
                  {reasoningItems.map((item) => (
                    <option key={item.id} value={item.id}>
                      #{item.id} {item.question}
                    </option>
                  ))}
                </select>
                {selectedExample ? (
                  <div className="qaExamplePreview">
                    <strong>{selectedExample.question}</strong>
                    <span>{qaReasoningChains(selectedExample).length} 条推理路径</span>
                    <button className="primary" onClick={() => showExampleAnswer(selectedExample)}>
                      <Play size={14} /> 展示到右侧
                    </button>
                  </div>
                ) : null}
              </>
            ) : null}
            {!qa.loading && !reasoningItems.length ? (
              <div className="quietBlock">当前数据集没有可展示的非空推理样例</div>
            ) : null}
          </div>
        </aside>

        <div className="qaChatPanel">
          <form className="chatInputBar" onSubmit={(e) => { e.preventDefault(); submitQuestion(inputText); }}>
            <input
              value={inputText}
              onChange={(e) => setInputText(e.target.value)}
              placeholder="输入相关问题进行语义匹配和图谱推理..."
              disabled={asking}
            />
            <button type="submit" disabled={asking || !inputText.trim()}>
              <Send size={16} /> 发送
            </button>
          </form>
          <div className="chatMessages">
            {messages.map((msg, index) => (
              <div key={index} className={`msgBubble ${msg.sender}`}>
                <div style={{ whiteSpace: "pre-line" }}>{msg.text}</div>
                {msg.reasoning && msg.reasoning.length > 0 && (
                  <div className="reasoningWrapper">
                    <div className="reasoningTitle">ToG 图拓扑检索推理路径 (Multi-hop Reasoning Path):</div>
                    <div className="stepperFlow">
                      {normalizeReasoningChains(msg.reasoning).slice(0, 4).map((chain, cIndex) => (
                        <div key={cIndex} style={{ marginBottom: "14px" }}>
                          <span style={{ fontSize: "11px", color: "var(--muted)", fontWeight: "bold", textTransform: "uppercase" }}>推理路径 #{cIndex + 1}:</span>
                          <div style={{ display: "flex", flexWrap: "wrap", gap: "6px", marginTop: "4px" }}>
                            {chain.map((step, sIndex) => (
                              <React.Fragment key={sIndex}>
                                <span className="badge" style={{ background: "rgba(255,255,255,0.05)" }}>{step[0]}</span>
                                <span className="relation" style={{ color: "var(--primary)", fontSize: "11px" }}>-- {step[1]} --&gt;</span>
                                {sIndex === chain.length - 1 && (
                                  <span className="badge" style={{ background: "rgba(56, 189, 248, 0.15)", border: "1px solid var(--primary)" }}>{step[2]}</span>
                                )}
                              </React.Fragment>
                            ))}
                          </div>
                        </div>
                      ))}
                    </div>
                  </div>
                )}
              </div>
            ))}
            {asking && (
              <div className="msgBubble assistant">
                <LoaderCircle className="spin" size={18} />
                <span style={{ marginLeft: "10px" }}>推理匹配中...</span>
              </div>
            )}
          </div>
        </div>
      </div>
    </section>
  );
}

function HistoryPage({ dataset }: { dataset: string }) {
  const [query, setQuery] = useState("");
  const history = useAsync<QaHistoryItem[]>(
    () => getJson("/qa/history", { dataset, q: query.trim() || undefined }),
    [dataset, query]
  );

  return (
    <section className="page">
      <div className="historyLayout">
        <article className="panel">
          <div className="tableTitle">
            <div>
              <span>历史问题查看</span>
              <h2>{datasetLabel(dataset)}问答记录</h2>
            </div>
            <div className="searchBox historySearch">
              <Search size={18} />
              <input value={query} onChange={(event) => setQuery(event.target.value)} placeholder="按问题关键词检索历史" />
            </div>
          </div>
          {history.loading ? <LoadingBlock label="读取历史问题..." /> : null}
          {history.error ? <ErrorBlock message={history.error} /> : null}
          <div className="historyList">
            {(history.data ?? []).map((item, index) => (
              <article key={`${item.id ?? index}-${item.question}`} className="historyItem">
                <div>
                  <span>{datasetLabel(item.datasetType ?? dataset)}</span>
                  <strong>{item.question}</strong>
                </div>
                <p>{item.answer}</p>
                {item.createTime ? <small>{item.createTime}</small> : null}
              </article>
            ))}
            {!history.loading && !(history.data ?? []).length ? (
              <div className="quietBlock">当前数据集还没有历史提问记录</div>
            ) : null}
          </div>
        </article>
      </div>
    </section>
  );
}

function PowerKeyTargetsPage() {
  const [query, setQuery] = useState("");
  const [sortBy, setSortBy] = useState("final_importance_score");
  const importance = useAsync<PtImportanceResult>(
    () => getJson("/powertopology/importance", { limit: 80, q: query.trim() || undefined, sort_by: sortBy }),
    [query, sortBy]
  );
  const [selected, setSelected] = useState<PtImportanceItem | null>(null);

  useEffect(() => {
    if (!selected && importance.data?.items[0]) setSelected(importance.data.items[0]);
  }, [importance.data, selected]);

  return (
    <section className="page">
      <div className="explicitLayout" style={{ gridTemplateColumns: "360px 1fr" }}>
        <article className="panel explicitSummary">
          <div className="summaryTop">
            <div>
              <span>当前数据集</span>
              <h2>电力数据</h2>
            </div>
            <Zap size={28} />
          </div>
          <div className="summaryWinner">
            <span>最高关键变电站</span>
            <strong>{selected?.name ?? "暂无"}</strong>
            <small>综合关键性：{formatScore(selected?.final_importance_score ?? 0)}</small>
          </div>
          {selected ? (
            <div className="properties">
              {[
                ["节点编号", selected.node_id],
                ["省市", `${selected.province}${selected.city ? ` / ${selected.city}` : ""}`],
                ["电压等级", selected.voltage_kv ? `${selected.voltage_kv}kV` : "未知"],
                ["连接度", selected.degree],
                ["社区编号", selected.community_id],
                ["PageRank", formatScore(selected.pagerank)]
              ].map(([label, value]) => (
                <div key={label} className="propRow">
                  <label>{label}</label>
                  <span>{String(value)}</span>
                </div>
              ))}
            </div>
          ) : null}
        </article>

        <article className="panel rankingPanel">
          <div className="tableTitle" style={{ marginBottom: "16px" }}>
            <div>
              <span>关键节点发现</span>
              <h2>电网变电站关键性排名</h2>
            </div>
            <div className="explicitControlRow">
              <div className="searchBox">
                <Search size={18} />
                <input value={query} onChange={(event) => setQuery(event.target.value)} placeholder="搜索变电站" />
              </div>
              <select value={sortBy} onChange={(event) => setSortBy(event.target.value)}>
                <option value="final_importance_score">综合关键性</option>
                <option value="topology_core_score">拓扑核心性</option>
                <option value="boundary_gateway_score">跨社团联络性</option>
                <option value="voltage_hub_score">高压枢纽性</option>
                <option value="betweenness_score">桥梁性</option>
              </select>
            </div>
          </div>
          {importance.loading ? <LoadingBlock label="读取电力关键节点..." /> : null}
          {importance.error ? <ErrorBlock message={importance.error} /> : null}
          <div className="rankTable">
            <div className="rankHead">
              <span>排序</span>
              <span>变电站与位置</span>
              <span>关键性得分</span>
            </div>
            <div className="rankRowList">
              {importance.data?.items.map((item) => (
                <button key={item.node_id} className={selected?.node_id === item.node_id ? "rankRow active" : "rankRow"} onClick={() => setSelected(item)}>
                  <b>{item.rank}</b>
                  <div className="rankNode">
                    <strong>{item.name}</strong>
                    <small>{item.province}{item.city ? ` / ${item.city}` : ""} / {item.voltage_kv ? `${item.voltage_kv}kV` : "未知电压"}</small>
                  </div>
                  <span className="score">{formatScore(item.final_importance_score)}</span>
                </button>
              ))}
            </div>
          </div>
        </article>
      </div>
    </section>
  );
}

function ExplicitNodePage({ dataset }: { dataset: string }) {
  if (dataset === "power") {
    return <PowerKeyTargetsPage />;
  }
  return <NonPowerExplicitNodePage dataset={dataset} />;
}

function NonPowerExplicitNodePage({ dataset }: { dataset: string }) {
  const datasets = useAsync<{ items: ExplicitDataset[] }>(
    () => getJson("/explicit-node-identification/datasets"),
    []
  );
  const [ranking, setRanking] = useState("matrix_pgtspr_top");
  const [query, setQuery] = useState("");
  const [entityType, setEntityType] = useState("");

  const activeDatasetName = dataset === "ep" ? "ep" : dataset === "hillary" ? "hillary" : "hillary"; // Default backup

  const activeDataset = datasets.data?.items.find((item) => item.dataset === activeDatasetName) ?? datasets.data?.items[0];
  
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
    [activeDataset?.dataset, ranking, query, entityType, dataset]
  );

  const rankingTypes = activeDataset?.ranking_types.length
    ? activeDataset.ranking_types
    : ["matrix_pgtspr_top", "projection_prior_top", "teleport_prior_top"];
  const typeEntries = Object.entries(activeDataset?.type_counts ?? {}).slice(0, 8);

  return (
    <section className="page">
      {datasets.error ? <ErrorBlock message={datasets.error} /> : null}
      {!activeDataset ? (
        <LoadingBlock label="读取排序度量中..." />
      ) : (
        <>
          <div className="explicitLayout" style={{ gridTemplateColumns: "350px 1fr" }}>
            <div style={{ display: "flex", flexDirection: "column", gap: "20px" }}>
              <article className="panel explicitSummary">
                <div className="summaryTop">
                  <div>
                    <span>当前激活子图</span>
                    <h2>{activeDataset.dataset.toUpperCase()}</h2>
                  </div>
                </div>
                <div className="compactMetrics">
                  <div className="metric" style={{ minHeight: "80px", padding: "12px" }}>
                    <span>人物/候选实体数</span>
                    <strong style={{ fontSize: "24px" }}>{activeDataset.node_count.toLocaleString()}</strong>
                  </div>
                  <div className="metric" style={{ minHeight: "80px", padding: "12px" }}>
                    <span>关联边数</span>
                    <strong style={{ fontSize: "24px" }}>{activeDataset.edge_count.toLocaleString()}</strong>
                  </div>
                </div>
              </article>

              <article className="panel typePanel">
                <h2>候选节点类型分布</h2>
                <div className="barList">
                  {typeEntries.map(([type, count]) => (
                    <div key={type} className={`barRow ${dataset}`}>
                      <span>{entityTypeLabel(type.toLowerCase())}</span>
                      <div className="barTrack">
                        <div className="barFill" style={{ width: `${Math.max(8, (count / Math.max(...typeEntries.map(([, n]) => n))) * 100)}%` }} />
                      </div>
                      <b>{count.toLocaleString()}</b>
                    </div>
                  ))}
                </div>
              </article>
            </div>

            <div style={{ display: "flex", flexDirection: "column", gap: "20px" }}>
              <article className="panel explicitControls" style={{ display: "grid", gridTemplateColumns: "1fr auto auto", alignItems: "center", gap: "16px" }}>
                <div className="searchBox">
                  <Search size={18} />
                  <input value={query} onChange={(event) => setQuery(event.target.value)} placeholder="按实体名称检索..." />
                </div>
                <select value={entityType} onChange={(event) => setEntityType(event.target.value)} style={{ height: "46px", background: "#fff", border: "1px solid var(--line)", borderRadius: "8px", padding: "0 14px" }}>
                  <option value="">全部类型</option>
                  {Object.keys(activeDataset.type_counts).map((type) => (
                    <option key={type} value={type}>
                      {entityTypeLabel(type.toLowerCase())}
                    </option>
                  ))}
                </select>
                <div className="rankingTabs" style={{ display: "flex", gap: "8px" }}>
                  {rankingTypes.map((item) => (
                    <button key={item} className={ranking === item ? "active" : ""} style={{ height: "46px" }} onClick={() => setRanking(item)}>
                      {rankingLabel(item).split(" ")[0]}
                    </button>
                  ))}
                </div>
              </article>

              <article className="panel rankingPanel" style={{ flex: 1 }}>
                <div className="tableTitle" style={{ display: "flex", justifyContent: "space-between", marginBottom: "16px" }}>
                  <div>
                    <span>候选排名列表</span>
                    <h2>网络关键人物挖掘结果</h2>
                  </div>
                  <small style={{ color: "var(--muted)" }}>已展示 {rankings.data?.items.length ?? 0} 个结果，共 {rankings.data?.total_available ?? 0} 个</small>
                </div>
                
                {rankings.error ? <ErrorBlock message={rankings.error} /> : null}
                {rankings.loading ? <LoadingBlock label="计算节点排名分布中..." /> : null}
                
                <div className="rankTable" style={{ border: "1px solid var(--line)", borderRadius: "8px", overflow: "hidden" }}>
                  <div className="rankHead">
                    <span>排序</span>
                    <span>节点名称</span>
                    <span>综合关键性得分</span>
                  </div>
                  <div className="rankRowList">
                    {rankings.data?.items.map((item) => (
                      <div key={`${item.rank}-${item.entity_id}`} className="rankRow">
                        <b>{item.rank}</b>
                        <div className="rankNode">
                          <strong>{item.name}</strong>
                        </div>
                        <span className="score">{formatScore(item.score)}</span>
                      </div>
                    ))}
                  </div>
                </div>
              </article>
            </div>
          </div>
        </>
      )}
    </section>
  );
}

function CommunitiesPage({
  dataset,
  communities,
  onExploreNode
}: {
  dataset: string;
  communities: ReturnType<typeof useAsync<Communities>>;
  onExploreNode: (nodeId: string) => void;
}) {
  const [selectedCommunityId, setSelectedCommunityId] = useState<string | null>(null);
  const [typeFilter, setTypeFilter] = useState("");
  const [selectedNodeId, setSelectedNodeId] = useState<string | null>(null);
  const selectedCommunity = communities.loading
    ? undefined
    : communities.data?.communities.find((item) => item.community_id === selectedCommunityId)
      ?? communities.data?.communities[0];

  useEffect(() => {
    if (!communities.loading && !selectedCommunityId && communities.data?.communities[0]) {
      setSelectedCommunityId(communities.data.communities[0].community_id);
    }
  }, [communities.data, communities.loading, selectedCommunityId]);

  useEffect(() => {
    setSelectedCommunityId(null);
    setTypeFilter("");
    setSelectedNodeId(null);
  }, [dataset]);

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
      return getJson("/communities", { dataset, level: "final", community_id: selectedCommunity.community_id, limit: dataset === "power" ? 320 : 180 });
    },
    [dataset, selectedCommunity?.community_id]
  );

  const typeOptions = Object.keys(detail.data?.dominant_types ?? {});
  const selectedTypeEntries = Object.entries(detail.data?.dominant_types ?? selectedCommunity?.dominant_types ?? {})
    .sort((a, b) => b[1] - a[1]);
  const selectedTypeTotal = Math.max(1, selectedTypeEntries.reduce((sum, [, count]) => sum + count, 0));
  const visibleNodes = useMemo(() => {
    const nodes = detail.data?.nodes ?? [];
    if (!typeFilter) return nodes;
    return nodes.filter((node) => node.type.toLowerCase() === typeFilter);
  }, [detail.data, typeFilter]);
  const communityGraph = useMemo<Subgraph>(() => {
    const detailNodes = detail.data?.nodes ?? [];
    const detailEdges = detail.data?.edges ?? [];
    const graphNodeLimit = dataset === "power" ? 88 : 120;
    const selectedNeighborIds = new Set<string>();
    if (selectedNodeId) {
      selectedNeighborIds.add(selectedNodeId);
      detailEdges.forEach((edge) => {
        if (edge.source === selectedNodeId) selectedNeighborIds.add(edge.target);
        if (edge.target === selectedNodeId) selectedNeighborIds.add(edge.source);
      });
    }
    const edgeEndpointIds = new Set<string>();
    detailEdges.forEach((edge) => {
      edgeEndpointIds.add(edge.source);
      edgeEndpointIds.add(edge.target);
    });
    const rankedNodes = [...detailNodes].sort((a, b) => {
      const bLinked = edgeEndpointIds.has(b.id) ? 1 : 0;
      const aLinked = edgeEndpointIds.has(a.id) ? 1 : 0;
      if (bLinked !== aLinked) return bLinked - aLinked;
      return (b.score ?? b.degree ?? 0) - (a.score ?? a.degree ?? 0);
    });
    const graphNodeIds = new Set<string>();
    rankedNodes.slice(0, graphNodeLimit).forEach((node) => graphNodeIds.add(node.id));
    selectedNeighborIds.forEach((id) => graphNodeIds.add(id));
    const nodes = detailNodes.filter((node) => graphNodeIds.has(node.id)).map((node) => ({
      id: node.id,
      label: node.name || node.id,
      types: [node.type],
      degree: Math.max(1, Number(node.degree ?? 1)),
      properties: {
        数据集: datasetLabel(dataset),
        社区编号: detail.data?.community_id ?? "",
        "电压等级(kV)": node.voltage_kv ?? 0,
        关键性: node.score ?? 0
      }
    }));
    const ids = new Set(nodes.map((node) => node.id));
    const rawEdges = detailEdges.filter((edge) => ids.has(edge.source) && ids.has(edge.target));
    const fallbackEdges = rawEdges.length || nodes.length < 2
      ? rawEdges
      : nodes.slice(1, Math.min(nodes.length, 36)).map((node) => ({ source: nodes[0].id, target: node.id, relation: "同属群组" }));
    return {
      root: selectedNodeId && ids.has(selectedNodeId) ? selectedNodeId : nodes[0]?.id ?? "",
      found: true,
      nodes,
      edges: fallbackEdges
    };
  }, [detail.data, dataset, selectedNodeId]);

  return (
    <section className="page">
      {communities.error ? <ErrorBlock message={communities.error} /> : null}
      {communities.loading ? <LoadingBlock label="载入图谱社团群组..." /> : null}
      <div className="datasetInputBar">
        <label>输入数据集</label>
        <input value={datasetLabel(dataset)} readOnly />
      </div>
      <div className="communityWorkbench">
        <div className="communityGrid" style={{ maxHeight: "calc(100vh - 150px)", overflowY: "auto" }}>
          {communities.data?.communities.map((community) => (
            <button
              key={community.community_id}
              className={community.community_id === selectedCommunity?.community_id ? "communityCard active" : "communityCard"}
              onClick={() => {
                setSelectedCommunityId(community.community_id);
                setTypeFilter("");
                setSelectedNodeId(null);
              }}
            >
              <span>关系群组 #{community.community_id}</span>
              <strong>{community.theme}</strong>
              <div className="communityTypeStrip">
                {Object.entries(community.dominant_types ?? {}).map(([type, count]) => (
                  <i
                    key={`${community.community_id}-${type}`}
                    style={{
                      width: `${Math.max(8, (count / Math.max(1, community.node_count)) * 100)}%`,
                      background: toneColor(nodeTone(type))
                    }}
                    title={`${entityTypeLabel(type)} ${count}`}
                  />
                ))}
              </div>
              <div className="communityMeta" style={{ display: "flex", justifyContent: "space-between", marginTop: "12px", fontSize: "11px", color: "var(--muted)" }}>
                <b>{community.node_count.toLocaleString()} 实体数</b>
                <span>{Object.keys(community.dominant_types ?? {}).map(entityTypeLabel).join(" / ")}</span>
              </div>
            </button>
          ))}
          {!communities.loading && communities.data && !communities.data.communities.length ? (
            <div className="quietBlock">当前数据集没有可展示的社团或关键实体邻域</div>
          ) : null}
        </div>

        <aside className="panel communityDetail">
          {!selectedCommunity ? (
            <LoadingBlock />
          ) : (
            <>
              <div className="detailHead">
                <div>
                  <span>选中关系群组</span>
                  <h2>{selectedCommunity.theme}</h2>
                </div>
                <b>{(detail.data?.node_count ?? selectedCommunity.node_count).toLocaleString()} 节点数</b>
              </div>
              <div className="communityTypePanel">
                {selectedTypeEntries.map(([type, count]) => (
                  <button
                    key={`type-${type}`}
                    className={typeFilter === type.toLowerCase() ? "active" : ""}
                    onClick={() => setTypeFilter(typeFilter === type.toLowerCase() ? "" : type.toLowerCase())}
                  >
                    <span>
                      <i style={{ background: toneColor(nodeTone(type)) }} />
                      {entityTypeLabel(type)}
                    </span>
                    <b>{count.toLocaleString()}</b>
                    <em style={{ width: `${(count / selectedTypeTotal) * 100}%`, background: toneColor(nodeTone(type)) }} />
                  </button>
                ))}
              </div>
              <div className="communityGraphBox">
                <EvidenceMap
                  graph={communityGraph}
                  selectedId={selectedNodeId}
                  onSelect={(entity) => setSelectedNodeId(entity.id)}
                  layoutName="cose"
                  compact={dataset !== "power"}
                  highlightRootByDefault={false}
                />
              </div>
              
              <div className="rankingTabs compactTabs" style={{ margin: "14px 0", display: "flex", gap: "8px", flexWrap: "wrap" }}>
                <button className={!typeFilter ? "active" : ""} style={{ padding: "4px 10px", fontSize: "12px" }} onClick={() => setTypeFilter("")}>全部</button>
                {typeOptions.map((type) => (
                  <button key={type} className={typeFilter === type ? "active" : ""} style={{ padding: "4px 10px", fontSize: "12px" }} onClick={() => setTypeFilter(type)}>
                    {entityTypeLabel(type)} {detail.data?.dominant_types[type]}
                  </button>
                ))}
              </div>
              {detail.loading ? <LoadingBlock label="加载社团成员列表..." /> : null}
              {detail.error ? <ErrorBlock message={detail.error} /> : null}
              <div className="communityNodeList" style={{ maxHeight: "250px", overflowY: "auto", display: "flex", flexDirection: "column", gap: "6px" }}>
                {visibleNodes.map((node, index) => (
                  <button
                    key={`${selectedCommunity.community_id}-${node.id}-${index}`}
                    className={selectedNodeId === node.id ? "communityNode active" : "communityNode"}
                    style={{
                      display: "flex", width: "100%", padding: "8px 10px", border: "1px solid var(--line)", 
                      background: selectedNodeId === node.id ? "var(--primary-soft)" : "rgba(255,255,255,0.55)", borderRadius: "8px", textAlign: "left", alignItems: "center", gap: "10px"
                    }}
                    onClick={() => setSelectedNodeId(node.id)}
                    onDoubleClick={() => onExploreNode(node.id)}
                  >
                    <span className={`dot ${nodeTone(node.type)}`} style={{ width: "6px", height: "6px", borderRadius: "50%", background: toneColor(nodeTone(node.type)) }} />
                    <strong style={{ flex: 1, fontSize: "13px" }}>{node.name || node.id}</strong>
                    <span className="badge" style={{ fontSize: "10px" }}>{entityTypeLabel(node.type.toLowerCase())}</span>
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
  onSelect,
  failedNodeId
}: {
  graph: PtSubgraph | null;
  selectedId: string | null;
  onSelect: (node: PtNode) => void;
  failedNodeId: string | null;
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
        const isFailed = node.id === failedNodeId;
        const label = compactText(node.name || node.id, 18);
        const size = isRoot ? 56 : Math.max(26, Math.min(58, 26 + (score / maxScore) * 20 + (Math.sqrt(degree) / Math.sqrt(maxDegree)) * 10));
        const labelWidth = `${Math.max(38, Math.min(94, size * 1.02))}px`;
        const fontSize = isRoot ? 12 : Math.max(8.5, Math.min(11, size / 6.6));
        const selectedSize = Math.min(94, Math.max(size * 1.35, 62));
        const selectedFontSize = Math.min(14.5, Math.max(fontSize * 1.22, 11));
        return {
          data: {
            id: node.id,
            label,
            displayLabel: isRoot || score > maxScore * 0.65 ? label : "",
            color: isFailed ? "#fee2e2" : ptVoltageFillColor(node.voltage_kv),
            borderColor: isFailed ? "#b91c1c" : ptNodeTypeColor(node.type),
            labelWidth,
            fontSize,
            selectedSize,
            selectedFontSize,
            riskSize: Math.min(76, Math.max(size * 1.22, 42)),
            riskFontSize: Math.min(12.5, Math.max(fontSize * 1.12, 10)),
            failedSize: Math.min(112, Math.max(size * 1.7, 82)),
            failedFontSize: Math.min(16, Math.max(fontSize * 1.35, 12.5)),
            size
          },
          classes: `${isRoot ? "root" : ""} ${isFailed ? "failed" : ""}`
        };
      }),
      ...graph.edges.map((edge, index) => {
        const involvesFail = edge.source === failedNodeId || edge.target === failedNodeId;
        return {
          data: {
            id: `${edge.source}_${edge.target}_${index}`,
            source: edge.source,
            target: edge.target,
            label: edge.relation,
            displayLabel: index < 10 ? edge.relation : ""
          },
          classes: involvesFail ? "failedRel" : ""
        };
      })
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
            color: "#0f172a",
            "font-size": "data(fontSize)",
            "font-weight": 700,
            "text-valign": "center",
            "text-halign": "center",
            "text-margin-y": 0,
            "text-wrap": "wrap",
            "text-max-width": "data(labelWidth)",
            "text-outline-width": 0,
            "border-width": 1.45,
            "border-color": "rgba(15,23,42,0.34)",
            "background-opacity": 0.94
          }
        },
        {
          selector: "node.root",
          style: {
            "border-width": 2.4,
            "border-color": "rgba(15,23,42,0.46)",
            label: "data(label)",
            "font-weight": 800
          }
        },
        {
          selector: "node.failed",
          style: {
            "border-color": "#dc2626",
            "border-width": 5,
            "background-color": "#fecaca",
            label: "data(label)",
            color: "#991b1b",
            width: "data(failedSize)",
            height: "data(failedSize)",
            "font-size": "data(failedFontSize)",
            "z-index": 20
          }
        },
        {
          selector: "edge",
          style: {
            width: 0.72,
            "curve-style": "bezier",
            "line-color": "rgba(15,23,42,0.18)",
            opacity: 0.54,
            label: "data(displayLabel)",
            color: "#475569",
            "font-size": 8,
            "text-background-color": "#ffffff",
            "text-background-opacity": 0.9,
            "text-background-padding": "2px",
            "text-rotation": "autorotate"
          }
        },
        {
          selector: "edge.failedRel",
          style: {
            "line-color": "#ef4444",
            width: 2.4,
            opacity: 0.88,
            "line-style": "dashed",
            "target-arrow-shape": "triangle",
            "target-arrow-color": "#ef4444"
          }
        },
        {
          selector: "node.riskNeighbor",
          style: {
            opacity: 1,
            "border-color": "#f97316",
            "border-width": 2.8,
            label: "data(label)",
            width: "data(riskSize)",
            height: "data(riskSize)",
            "font-size": "data(riskFontSize)",
            "background-opacity": 1,
            "z-index": 12
          }
        },
        {
          selector: ".faded",
          style: { opacity: 0.18, label: "" }
        },
        {
          selector: "node.highlighted",
          style: { opacity: 1, label: "data(label)", "border-color": "rgba(15,23,42,0.48)", "border-width": 2.2 }
        },
        {
          selector: "edge.highlighted",
          style: { opacity: 0.72, width: 1.45, "line-color": "rgba(15,23,42,0.34)" }
        },
        {
          selector: "node.selected",
          style: {
            label: "data(label)",
            "border-color": "rgba(15,23,42,0.62)",
            "border-width": 3.2,
            width: "data(selectedSize)",
            height: "data(selectedSize)",
            "font-size": "data(selectedFontSize)"
          }
        }
      ],
      layout: {
        name: "cose",
        animate: false,
        fit: true,
        padding: 94,
        nodeRepulsion: 12200,
        idealEdgeLength: 116,
        edgeElasticity: 100,
        gravity: 0.24,
        numIter: 1000,
        randomize: true
      }
    });

    cy.on("tap", "node", (event) => {
      const nodeId = event.target.id();
      const node = nodesById.get(nodeId);
      if (node) onSelect(node);
      highlightCytoscapeNeighborhood(cy, nodeId);
      focusCytoscapeNeighborhoodBounded(cy, nodeId);
    });
    cy.on("tap", (event) => {
      if (event.target === cy) highlightCytoscapeNeighborhood(cy, null);
    });
    cyRef.current = cy;
    const initialSelectedId = selectedId ?? graph.root;
    if (failedNodeId) {
      cy.elements().removeClass("faded highlighted selected alertNode riskNeighbor");
      const failedNode = cy.getElementById(failedNodeId);
      if (failedNode.length) {
        failedNode.addClass("failed selected");
        failedNode.neighborhood("node").addClass("riskNeighbor");
      }
    } else {
      highlightCytoscapeNeighborhood(cy, initialSelectedId);
    }
    const resizeTimer = window.setTimeout(() => {
      if (cyRef.current !== cy) return;
      cy.resize();
      if (failedNodeId) {
        focusCytoscapeFailure(cy, failedNodeId);
      } else if (initialSelectedId) {
        focusCytoscapeNeighborhoodBounded(cy, initialSelectedId);
      } else {
        cy.fit(undefined, 110);
      }
    }, 120);

    return () => {
      window.clearTimeout(resizeTimer);
      cy.destroy();
      if (cyRef.current === cy) cyRef.current = null;
    };
  }, [graph, nodesById, failedNodeId, selectedId]);

  useEffect(() => {
    if (!cyRef.current) return;
    if (failedNodeId) {
      cyRef.current.elements().removeClass("faded highlighted selected alertNode riskNeighbor");
      const failedNode = cyRef.current.getElementById(failedNodeId);
      if (failedNode.length) {
        failedNode.addClass("failed selected");
        failedNode.neighborhood("node").addClass("riskNeighbor");
      }
      focusCytoscapeFailure(cyRef.current, failedNodeId);
      return;
    }
    const activeId = selectedId ?? graph?.root ?? null;
    highlightCytoscapeNeighborhood(cyRef.current, activeId);
    focusCytoscapeNeighborhoodBounded(cyRef.current, activeId);
  }, [selectedId, graph?.root, failedNodeId]);

  if (!graph) return <LoadingBlock label="正在绘制电网拓扑" />;
  if (!graph.found) return <div className="quietBlock">当前节点不在电网拓扑数据中</div>;
  if (!graph.nodes.length) return <div className="quietBlock">没有可展示的拓扑邻域</div>;

  return (
    <div className="mapShell ptMapShell" style={{ height: "560px", position: "relative" }}>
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

function PowerGridWebGlMap({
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
  const [viewState, setViewState] = useState({
    longitude: 104.5,
    latitude: 31.8,
    zoom: 3.45,
    pitch: 0,
    bearing: 0
  });
  const nodes = data?.nodes ?? [];
  const edges = data?.edges ?? [];
  const maxScore = Math.max(0.01, ...nodes.map((node) => node.final_importance_score || node.importance_score || 0));
  const selectedNode = nodes.find((node) => node.id === selectedId);

  const lineData = useMemo(
    () => edges.map((edge) => ({ ...edge, path: edgePath(edge) })).filter((edge) => edge.path.length >= 2),
    [edges]
  );

  useEffect(() => {
    if (!selectedNode) return;
    setViewState((current) => clampPowerAsiaViewState({
      ...current,
      longitude: selectedNode.lon,
      latitude: selectedNode.lat,
      zoom: Math.max(current.zoom, 6.2)
    }));
  }, [selectedNode?.id]);

  const layers = useMemo(() => {
    const lineLayer = new PathLayer({
      id: "power-grid-lines",
      data: lineData,
      pickable: true,
      getPath: (edge) => edge.path,
      getColor: (edge) => {
        const active = edge.source === selectedId || edge.target === selectedId;
        return hexToRgba(active ? "#93c5fd" : ptVoltageColor(edge.voltage_kv ?? 0), active ? 165 : 58);
      },
      getWidth: (edge) => {
        const voltage = Number(edge.voltage_kv ?? 0);
        if (edge.source === selectedId || edge.target === selectedId) return 2.2;
        if (voltage >= 750) return 1.45;
        if (voltage >= 500) return 1.15;
        if (voltage >= 220) return 0.9;
        return 0.55;
      },
      widthUnits: "pixels",
      jointRounded: true,
      capRounded: true
    });

    const nodeLayer = new ScatterplotLayer({
      id: "power-grid-nodes",
      data: nodes,
      pickable: true,
      getPosition: (node) => [node.lon, node.lat],
      getFillColor: (node) => hexToRgba(ptVoltageColor(node.voltage_kv), node.id === selectedId ? 245 : 190),
      getLineColor: (node) => node.id === selectedId ? [255, 255, 255, 255] : [15, 23, 42, 90],
      getLineWidth: (node) => node.id === selectedId ? 2.5 : 0.7,
      lineWidthUnits: "pixels",
      stroked: true,
      radiusUnits: "meters",
      getRadius: (node) => {
        const score = node.final_importance_score || node.importance_score || 0;
        const voltage = Number(node.voltage_kv ?? 0);
        const voltageBoost = voltage >= 750 ? 1.35 : voltage >= 500 ? 1.18 : 1;
        return Math.max(900, Math.min(9000, (1100 + (score / maxScore) * 5200) * voltageBoost));
      },
      radiusMinPixels: 2.2,
      radiusMaxPixels: 14,
      onClick: (info) => {
        if (info.object) onSelect(info.object);
      }
    });

    const selectedHaloLayer = new ScatterplotLayer({
      id: "power-grid-selected-halo",
      data: selectedNode ? [selectedNode] : [],
      pickable: false,
      getPosition: (node) => [node.lon, node.lat],
      getFillColor: [245, 158, 11, 48],
      getLineColor: [245, 158, 11, 245],
      getLineWidth: 4,
      lineWidthUnits: "pixels",
      stroked: true,
      radiusUnits: "meters",
      getRadius: (node) => {
        const voltage = Number(node.voltage_kv ?? 0);
        return voltage >= 750 ? 17000 : voltage >= 500 ? 13500 : 10500;
      },
      radiusMinPixels: 20,
      radiusMaxPixels: 44
    });

    return [lineLayer, nodeLayer, selectedHaloLayer];
  }, [lineData, maxScore, nodes, onSelect, selectedId, selectedNode]);

  const tooltip = ({ object }: { object?: PtGeoNode | (PtGeoEdge & { path: [number, number][] }) }) => {
    if (!object) return null;
    if ("source" in object) {
      const voltage = object.voltage_kv ? `${object.voltage_kv}kV` : "未知电压";
      const length = object.length_m ? `${(object.length_m / 1000).toFixed(1)}km` : "未知长度";
      return {
        html: `<strong>输电线路</strong><br/>${object.source} → ${object.target}<br/>${voltage}，${length}`
      };
    }
    const place = [object.province, object.city].filter(Boolean).join("、") || "暂无行政区";
    return {
      html: `<strong>${object.name || object.id}</strong><br/>${place}<br/>${object.voltage_kv ? `${object.voltage_kv}kV` : "未知电压"}，连接度 ${object.degree ?? 0}<br/>关键性 ${formatScore(object.final_importance_score || object.importance_score || 0)}`
    };
  };

  return (
    <div className="powerWebglWrap">
      <DeckGL
        viewState={viewState}
        controller
        layers={layers}
        getTooltip={tooltip}
        onViewStateChange={({ viewState: nextViewState }) => setViewState(clampPowerAsiaViewState(nextViewState as typeof viewState))}
      >
        <MapLibreMap reuseMaps mapStyle={POWER_MAP_STYLE as never} attributionControl={false} />
      </DeckGL>
      <div className="powerMapHud">
        <div>
          <span>全量电网</span>
          <strong>{(data?.returned_nodes ?? nodes.length).toLocaleString()} / {(data?.total_nodes_in_view ?? nodes.length).toLocaleString()} 节点</strong>
        </div>
        <div>
          <span>真实线路轨迹</span>
          <strong>{(data?.returned_edges ?? edges.length).toLocaleString()} 条</strong>
        </div>
        <div>
          <span>当前选中</span>
          <strong>{selectedNode?.name || "未选择"}</strong>
        </div>
        <button type="button" onClick={onReset}>重置选择</button>
      </div>
      {selectedNode ? (
        <div className="powerSelectedCard">
          <span>已定位关键电站</span>
          <strong>{selectedNode.name || selectedNode.id}</strong>
          <small>{[selectedNode.province, selectedNode.city].filter(Boolean).join("、") || "暂无行政区"} · {selectedNode.voltage_kv ? `${selectedNode.voltage_kv}kV` : "未知电压"} · 关键性 {formatScore(selectedNode.final_importance_score || selectedNode.importance_score || 0)}</small>
        </div>
      ) : null}
    </div>
  );
}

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
    // Fetch directly from server mapping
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
  const topLabelIds = useMemo(() => new Set(
    [...activeNodes]
      .sort((a, b) => (b.final_importance_score || b.importance_score || 0) - (a.final_importance_score || a.importance_score || 0))
      .slice(0, detailReady || cityReady ? 10 : 14)
      .map((node) => node.id)
  ), [activeNodes, detailReady, cityReady]);
  const voltageStats = useMemo(() => {
    const order = ["1000kV+", "750kV+", "500kV+", "220kV+", "110kV+", "110kV以下", "未知"];
    const counts = new Map<string, number>();
    activeNodes.forEach((node) => {
      const label = ptVoltageBandLabel(Number(node.voltage_kv));
      counts.set(label, (counts.get(label) ?? 0) + 1);
    });
    return order.map((label) => ({ label, count: counts.get(label) ?? 0 })).filter((item) => item.count > 0);
  }, [activeNodes]);
  const provinceStats = useMemo(() => {
    const counts = new Map<string, number>();
    activeNodes.forEach((node) => {
      const key = node.province || "未知区域";
      counts.set(key, (counts.get(key) ?? 0) + 1);
    });
    return [...counts.entries()].sort((a, b) => b[1] - a[1]).slice(0, 6);
  }, [activeNodes]);

  useEffect(() => {
    if (!chartRef.current || !data || !activeNodes.length) return;
    if (!chinaMapRegistered) {
      echarts.registerMap("china-power", CHINA_GEO as never);
      chinaMapRegistered = true;
    }
    if (detailReady || cityReady) {
      echarts.registerMap(activeMapName, activeGeo as never);
    }

    const chart = echarts.init(chartRef.current);
    const nodeData = activeNodes.map((node) => {
      const score = node.final_importance_score || node.importance_score || 0;
      const showLabel = topLabelIds.has(node.id) || node.id === selectedId;
      return {
        name: node.name || node.id,
        value: [node.lon, node.lat, score],
        node,
        label: {
          show: showLabel,
          formatter: "{b}",
          position: "right",
          color: "#0f172a",
          fontSize: showLabel && node.id === selectedId ? 12 : 10,
          fontWeight: 700,
          backgroundColor: "rgba(255,255,255,0.82)",
          borderColor: "rgba(14,116,144,0.35)",
          borderWidth: 1,
          borderRadius: 4,
          padding: [3, 6]
        },
        itemStyle: {
          color: ptVoltageColor(node.voltage_kv),
          borderColor: node.id === selectedId ? "#f8fafc" : "rgba(255,255,255,0.82)",
          borderWidth: node.id === selectedId ? 3 : 1.2,
          shadowColor: ptVoltageColor(node.voltage_kv),
          shadowBlur: node.id === selectedId ? 22 : 8
        }
      };
    });
    const heatData = activeNodes.map((node) => [
      node.lon,
      node.lat,
      Math.max(0.0001, node.final_importance_score || node.importance_score || 0)
    ]);
    const lineData = activeEdges.map((edge) => {
      const active = edge.source === selectedId || edge.target === selectedId;
      const voltage = Number(edge.voltage_kv ?? 0);
      return {
        edge,
        coords: [
          [edge.source_lon, edge.source_lat],
          [edge.target_lon, edge.target_lat]
        ],
        lineStyle: {
          color: active ? "#f59e0b" : ptVoltageColor(voltage),
          width: active ? 3.0 : Math.max(0.7, Math.min(1.9, voltage ? voltage / 420 : 0.85)),
          opacity: active ? 0.95 : 0.34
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
      animationDuration: 750,
      tooltip: {
        trigger: "item",
        borderWidth: 0,
        backgroundColor: "rgba(10, 15, 30, 0.95)",
        borderColor: "rgba(255, 255, 255, 0.1)",
        textStyle: { color: "#f8fafc", fontSize: 13 },
        padding: [10, 14],
        formatter: (params: { data?: { node?: PtGeoNode; edge?: PtGeoEdge } }) => {
          const node = params.data?.node;
          const edge = params.data?.edge;
          if (edge) {
            const voltage = edge.voltage_kv ? `${edge.voltage_kv}kV` : "未知电压";
            const length = edge.length_m ? `${(edge.length_m / 1000).toFixed(1)}km` : "未知长度";
            return `<strong>输电线路</strong><br/>${edge.source} → ${edge.target}<br/>${voltage}，${length}`;
          }
          if (!node) return "";
          const place = [node.province, node.city].filter(Boolean).join("、") || "暂无行政区";
          const voltage = node.voltage_kv ? `${node.voltage_kv}kV` : "未知电压";
          const score = formatScore(node.final_importance_score || node.importance_score || 0);
          return `<strong>${node.name || node.id}</strong><br/>${place}<br/>${voltage}，连接度 ${node.degree ?? 0}<br/>关键性 ${score}`;
        }
      },
      visualMap: {
        show: false,
        min: 0,
        max: maxScore,
        seriesIndex: 0,
        inRange: { color: ["rgba(14,116,144,0.08)", "rgba(14,116,144,0.22)", "rgba(217,119,6,0.36)"] }
      },
      geo: {
        map: activeMapName,
        roam: true,
        zoom: cityReady ? 1.08 : detailReady ? 1.12 : 1.18,
        center: detailReady || cityReady ? undefined : [104.2, 35.8],
        scaleLimit: { min: detailReady || cityReady ? 0.75 : 0.9, max: 10 },
        label: {
          show: true,
          color: "rgba(15, 23, 42, 0.44)",
          fontSize: cityReady ? 13 : detailReady ? 12 : 11,
          fontWeight: 600
        },
        emphasis: {
          label: { show: true, color: "#0f172a", fontSize: 13, fontWeight: 700 },
          itemStyle: { areaColor: "rgba(14, 116, 144, 0.18)", borderColor: "#0e7490", borderWidth: 1.35 }
        },
        itemStyle: {
          areaColor: "rgba(226, 232, 240, 0.84)",
          borderColor: "rgba(71, 85, 105, 0.38)",
          borderWidth: 1.0,
          shadowColor: "rgba(15, 23, 42, 0.10)",
          shadowBlur: 18
        }
      },
      series: [
        {
          name: "关键性热度",
          type: "heatmap",
          coordinateSystem: "geo",
          data: heatData,
          zlevel: 1,
          pointSize: detailReady || cityReady ? 18 : 12,
          blurSize: detailReady || cityReady ? 24 : 18,
          minOpacity: 0.05,
          maxOpacity: 0.38
        },
        {
          name: "电网线路",
          type: "lines",
          coordinateSystem: "geo",
          data: lineData,
          zlevel: 2,
          silent: false,
          effect: { show: true, period: 7, trailLength: 0.18, symbolSize: 2.5, color: "#f59e0b" },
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
            return Math.max(5, Math.min(17, 5 + (score / maxScore) * 12));
          },
          emphasis: {
            scale: 1.35,
            label: {
              show: true,
              formatter: "{b}",
              position: "top",
              color: "#0f172a",
              fontSize: 12,
              fontWeight: 700,
              backgroundColor: "rgba(15, 23, 42, 0.9)",
              borderRadius: 6,
              padding: [4, 8],
              borderWidth: 1,
              borderColor: "var(--line)"
            }
          }
        },
        {
          name: "选中节点",
          type: "effectScatter",
          coordinateSystem: "geo",
          data: selectedData,
          zlevel: 4,
          rippleEffect: { scale: 4.5, brushType: "stroke" },
          symbolSize: 20,
          itemStyle: { color: "var(--primary)", shadowBlur: 20, shadowColor: "var(--primary)" },
          label: {
            show: Boolean(selectedNode),
            formatter: "{b}",
            position: "right",
            color: "#0f172a",
            fontSize: 13,
            fontWeight: 700,
            backgroundColor: "rgba(15, 23, 42, 0.9)",
            borderColor: "var(--primary)",
            borderWidth: 1,
            borderRadius: 6,
            padding: [4, 8]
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
  }, [data, activeNodes, activeEdges, activeMapName, activeGeo, detailReady, cityReady, selectedId, selectedNode, maxScore, topLabelIds, onSelect]);

  if (!data) return <LoadingBlock label="正在绘制全国电网分布图" />;
  if (!nodes.length) return <div className="quietBlock">当前筛选条件下没有可映射的经纬度节点。</div>;

  return (
    <div className="chinaMapShell" style={{ position: "relative" }}>
      <div ref={chartRef} className="chinaMapChart" role="img" aria-label="中国范围电网关键节点分布" />
      <div className="chinaMapStats">
        <div className="mapStatHead">
          <span>{cityReady ? selectedCityName : detailReady ? selectedProvinceName : "全国"}</span>
          <strong>{activeNodes.length.toLocaleString()} 节点 / {activeEdges.length.toLocaleString()} 线路</strong>
        </div>
        <div className="voltageLegend">
          {voltageStats.slice(0, 6).map((item) => (
            <span key={item.label}>
              <i style={{ background: ptVoltageColor(Number(item.label.replace(/[^\d.]/g, ""))) }} />
              {item.label}
              <b>{item.count}</b>
            </span>
          ))}
        </div>
        <div className="provinceRank">
          {provinceStats.map(([name, count]) => (
            <div key={name}>
              <span>{name}</span>
              <b>{count}</b>
            </div>
          ))}
        </div>
      </div>
      <div className="chinaMapInfo" style={{ position: "absolute", bottom: "16px", left: "16px", background: "rgba(255,255,255,0.92)", border: "1px solid var(--line)", padding: "14px 18px", borderRadius: "8px", display: "flex", flexDirection: "column", gap: "8px", backdropFilter: "blur(10px)", maxWidth: "320px" }}>
        <div>
          <span style={{ fontSize: "11px", color: "var(--primary)", fontWeight: "600", textTransform: "uppercase" }}>
            {cityReady ? "区县电网拓扑" : detailReady ? "省级电网拓扑" : "全国骨干输电网"}
          </span>
          <h3 style={{ margin: "4px 0", fontSize: "18px", fontWeight: "700" }}>{selectedNode?.name ?? "全国骨干节点分布"}</h3>
          <p style={{ margin: 0, fontSize: "12px", color: "var(--muted)", lineHeight: "1.4" }}>
            {selectedNode
              ? cityReady
                ? `${selectedCityName}区县网架已载入`
                : detailReady
                ? `${selectedProvinceName}电网节点分布`
                : [selectedNode.province, selectedNode.city].filter(Boolean).join("、")
              : "图上节点大小代表了该站在拓扑中的综合风险与重要性。"}
          </p>
          {selectedNode ? (
            <button className="textAction" style={{ color: "var(--primary)", marginTop: "8px", border: 0, background: "transparent", cursor: "pointer", fontSize: "12px", fontWeight: "600" }} type="button" onClick={onReset}>
              &lt; 返回全国骨干网
            </button>
          ) : null}
        </div>
      </div>
    </div>
  );
}

function PowerTopologyPage() {
  const overview = useAsync<PtOverview>(() => getJson("/powertopology/overview"), []);
  const communities = useAsync<PtCommunityList>(() => getJson("/powertopology/communities", { limit: 48 }), []);
  const [query, setQuery] = useState("");
  const [nodeType, setNodeType] = useState("");
  const [province, setProvince] = useState("");
  const [minVoltage, setMinVoltage] = useState(0);
  const [sortBy, setSortBy] = useState("final_importance_score");
  const [displayLimit, setDisplayLimit] = useState(90000);
  const [selectedNode, setSelectedNode] = useState<PtNode | null>(null);
  const [selectedCommunityId, setSelectedCommunityId] = useState<string | null>(null);
  const [failedNodeId, setFailedNodeId] = useState<string | null>(null);
  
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

  const subgraph = useAsync<PtSubgraph>(
    () => {
      if (!selectedNode?.id) return Promise.resolve({ root: "", found: true, nodes: [], edges: [] });
      return getJson("/powertopology/subgraph", { entity: selectedNode.id, depth: 2, limit: 110 });
    },
    [selectedNode?.id]
  );

  const geoMap = useAsync<PtGeoMapResult>(
    () => getJson("/powertopology/viewport", {
      min_lon: POWER_ASIA_VIEW.minLon,
      max_lon: POWER_ASIA_VIEW.maxLon,
      min_lat: POWER_ASIA_VIEW.minLat,
      max_lat: POWER_ASIA_VIEW.maxLat,
      limit: displayLimit,
      edge_limit: Math.min(120000, Math.max(12000, displayLimit * 2)),
      q: query.trim() || undefined,
      node_type: nodeType || undefined,
      province: province.trim() || undefined,
      min_voltage: minVoltage || undefined,
      sort_by: "final_importance_score"
    }),
    [query, nodeType, province, minVoltage, displayLimit]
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
  const importanceItems = importance.data?.items ?? [];
  const selectedRankItem = importanceItems.find((item) => item.node_id === selectedNode?.id) ?? null;

  // Compute simulated impacted nodes from subgraph
  const impactedNodesCount = useMemo(() => {
    if (!failedNodeId || !subgraph.data) return 0;
    return subgraph.data.nodes.filter(n => n.id !== failedNodeId).length;
  }, [failedNodeId, subgraph.data]);

  return (
    <section className="page">
      {overview.error ? <ErrorBlock message={overview.error} /> : null}
      {!overview.data ? (
        <LoadingBlock label="电网骨干网络载入中..." />
      ) : (
        <>
          <div className="metricGrid ptMetrics">
            <div className="metric power">
              <span>电网骨干节点</span>
              <strong>{overview.data.node_count.toLocaleString()}</strong>
            </div>
            <div className="metric power">
              <span>输电网架线路</span>
              <strong>{overview.data.edge_count.toLocaleString()}</strong>
            </div>
            <div className="metric power">
              <span>划分社区数量</span>
              <strong>{overview.data.community_count}</strong>
            </div>
            <div className="metric power">
              <span>评分关键节点</span>
              <strong>{overview.data.importance_node_count}</strong>
            </div>
          </div>

          <article className="panel ptControlBar" style={{ display: "grid", gridTemplateColumns: "1fr auto auto auto auto auto", alignItems: "center" }}>
            <div className="searchBox">
              <Search size={18} />
              <input value={query} onChange={(event) => setQuery(event.target.value)} placeholder="搜索电网节点名称..." />
            </div>
            <select value={nodeType} onChange={(event) => setNodeType(event.target.value)} style={{ height: "46px", background: "#fff", border: "1px solid var(--line)", borderRadius: "8px", padding: "0 12px" }}>
              <option value="">全部节点</option>
              {typeEntries.map(([type]) => (
                <option key={type} value={type}>{ptNodeTypeLabel(type)}</option>
              ))}
            </select>
            <select value={displayLimit} onChange={(event) => setDisplayLimit(Number(event.target.value))} style={{ height: "46px", background: "#fff", border: "1px solid var(--line)", borderRadius: "8px", padding: "0 12px" }}>
              <option value={90000}>全部节点</option>
              <option value={5000}>前 5000</option>
              <option value={10000}>前 10000</option>
              <option value={20000}>前 20000</option>
              <option value={50000}>前 50000</option>
            </select>
            <input value={province} onChange={(event) => setProvince(event.target.value)} style={{ height: "46px", background: "#fff", border: "1px solid var(--line)", borderRadius: "8px", padding: "0 12px", width: "120px" }} placeholder="省份，如 广东" />
            <select value={minVoltage} onChange={(event) => setMinVoltage(Number(event.target.value))} style={{ height: "46px", background: "#fff", border: "1px solid var(--line)", borderRadius: "8px", padding: "0 12px" }}>
              <option value={0}>全部电压</option>
              <option value={110}>110kV 以上</option>
              <option value={220}>220kV 以上</option>
              <option value={500}>500kV 以上</option>
              <option value={750}>750kV 以上</option>
            </select>
            <select value={sortBy} onChange={(event) => setSortBy(event.target.value)} style={{ height: "46px", background: "#fff", border: "1px solid var(--line)", borderRadius: "8px", padding: "0 12px" }}>
              <option value="final_importance_score">综合关键性</option>
              <option value="explicit_final_importance_score">显式综合评分</option>
              <option value="blended_score">交付重排评分</option>
              <option value="web_evidence_score">外部证据评分</option>
              <option value="structure_support_score">结构支撑评分</option>
              <option value="connectivity_pca_score">连接性综合</option>
              <option value="topology_core_score">拓扑核心性</option>
              <option value="boundary_gateway_score">跨群组联络性</option>
              <option value="voltage_hub_score">高压枢纽性</option>
              <option value="source_access_score">电源接入性</option>
              <option value="betweenness_score">通道桥梁性</option>
            </select>
          </article>

          <div className="ptUpperGrid">
            <article className="panel ptGeoPanel">
              <div className="tableTitle" style={{ display: "flex", justifyContent: "space-between", marginBottom: "16px" }}>
                <div>
                  <span>骨干电网拓扑</span>
                  <h2>国家电网全量映射</h2>
                </div>
                <small style={{ color: "var(--muted)" }}>
                  已绘制 {(geoMap.data?.returned_nodes ?? geoMap.data?.nodes.length ?? 0).toLocaleString()} 个节点，{(geoMap.data?.returned_edges ?? geoMap.data?.edges.length ?? 0).toLocaleString()} 条线路
                </small>
              </div>
              {geoMap.error ? <ErrorBlock message={geoMap.error} /> : null}
              {geoMap.loading ? <LoadingBlock label="电网全量数据载入中..." /> : null}
              <PowerGridWebGlMap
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
              <div className="tableTitle" style={{ display: "flex", justifyContent: "space-between", marginBottom: "14px" }}>
                <div>
                  <span>关键站点</span>
                  <h2>电网关键站点排名</h2>
                </div>
                <small style={{ color: "var(--muted)" }}>Top {importance.data?.items.length ?? 0}</small>
              </div>
              {importance.error ? <ErrorBlock message={importance.error} /> : null}
              {importance.loading ? <LoadingBlock label="评估关键节点中..." /> : null}
              <select
                className="ptRankSelect"
                value={selectedRankItem?.node_id ?? ""}
                onChange={(event) => {
                  const item = importanceItems.find((rankItem) => rankItem.node_id === event.target.value);
                  if (!item) {
                    setSelectedNode(null);
                    setSelectedCommunityId(null);
                    return;
                  }
                  setSelectedNode(ptNodeFromImportance(item));
                  setSelectedCommunityId(item.community_id);
                }}
              >
                <option value="">选择关键站点</option>
                {importanceItems.map((item) => (
                  <option key={item.node_id} value={item.node_id}>
                    {item.rank}. {item.name} · {item.voltage_kv ? `${item.voltage_kv}kV` : "未知"} · {formatScore(item.final_importance_score)}
                  </option>
                ))}
              </select>
              {selectedRankItem ? (
                <div className="ptRankSelected">
                  <span>当前站点</span>
                  <strong>{selectedRankItem.name}</strong>
                  <small>{[selectedRankItem.province, selectedRankItem.city].filter(Boolean).join("、") || "暂无行政区"} · {selectedRankItem.voltage_kv ? `${selectedRankItem.voltage_kv}kV` : "未知电压"}</small>
                  <b>{formatScore(selectedRankItem.final_importance_score)}</b>
                </div>
              ) : null}
              <div className="ptRankList">
                {importanceItems.map((item) => (
                  <button
                    key={item.node_id}
                    className={selectedNode?.id === item.node_id ? "ptRankItem active" : "ptRankItem"}
                    onClick={() => {
                      setSelectedNode(ptNodeFromImportance(item));
                      setSelectedCommunityId(item.community_id);
                    }}
                  >
                    <b>{item.rank}</b>
                    <span className="ptRankName">
                      <strong>{item.name}</strong>
                      <small>{item.province}{item.city ? `、${item.city}` : ""}</small>
                    </span>
                    <span className="ptRankVoltage" style={{ color: ptVoltageColor(item.voltage_kv) }}>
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
              <div className="graphHeader" style={{ display: "flex", justifyContent: "space-between", alignItems: "center", borderBottom: "1px solid var(--line)", paddingBottom: "12px", marginBottom: "12px" }}>
                <div>
                  <span>拓扑子图邻域</span>
                  <h2>{selectedNode?.name || "请选择变电站站点"}</h2>
                </div>
                <b className="ptScoreBadge" style={{ background: "rgba(234,179,8,0.15)", color: "#eab308", border: "1px solid #eab308", padding: "4px 10px", borderRadius: "6px" }}>
                  得分: {formatScore(selectedScore)}
                </b>
              </div>
              {subgraph.error ? <ErrorBlock message={subgraph.error} /> : null}
              <PtTopologyMap graph={subgraph.data} selectedId={selectedNode?.id ?? null} onSelect={setSelectedNode} failedNodeId={failedNodeId} />
            </article>

            <aside className="panel ptDetailPanel" style={{ display: "flex", flexDirection: "column", gap: "16px" }}>
              <div className="detailHead">
                <div>
                  <span>变电站节点解释</span>
                  <h2>{selectedNode?.name ?? "暂无选择"}</h2>
                </div>
              </div>
              {selectedNode ? (
                <>
                  <div className="ptExplainGrid" style={{ display: "grid", gridTemplateColumns: "1fr 1fr", gap: "12px", fontSize: "13px" }}>
                    <div style={{ padding: "10px", background: "#f8fafc", borderRadius: "8px" }}>
                      <span style={{ display: "block", color: "var(--muted)", fontSize: "11px" }}>综合关键度:</span>
                      <strong style={{ fontSize: "16px", color: "var(--primary)" }}>{formatScore(selectedScore)}</strong>
                    </div>
                    <div style={{ padding: "10px", background: "#f8fafc", borderRadius: "8px" }}>
                      <span style={{ display: "block", color: "var(--muted)", fontSize: "11px" }}>电压等级:</span>
                      <strong style={{ fontSize: "16px" }}>{selectedNode.voltage_kv ? `${selectedNode.voltage_kv}kV` : "未知"}</strong>
                    </div>
                    <div style={{ padding: "10px", background: "#f8fafc", borderRadius: "8px" }}>
                      <span style={{ display: "block", color: "var(--muted)", fontSize: "11px" }}>拓扑连接度:</span>
                      <strong style={{ fontSize: "16px" }}>{selectedNode.degree?.toLocaleString() ?? 0} 条</strong>
                    </div>
	                    <div style={{ padding: "10px", background: "#f8fafc", borderRadius: "8px" }}>
	                      <span style={{ display: "block", color: "var(--muted)", fontSize: "11px" }}>关联社团ID:</span>
	                      <strong style={{ fontSize: "16px" }}>{selectedNode.community_id || "未分组"}</strong>
	                    </div>
	                    {selectedNode.key_node_type ? (
	                      <div style={{ padding: "10px", background: "#f8fafc", borderRadius: "8px" }}>
	                        <span style={{ display: "block", color: "var(--muted)", fontSize: "11px" }}>关键角色:</span>
	                        <strong style={{ fontSize: "13px" }}>{selectedNode.key_node_type}</strong>
	                      </div>
	                    ) : null}
	                    {selectedNode.blended_score ? (
	                      <div style={{ padding: "10px", background: "#f8fafc", borderRadius: "8px" }}>
	                        <span style={{ display: "block", color: "var(--muted)", fontSize: "11px" }}>交付重排:</span>
	                        <strong style={{ fontSize: "16px", color: "var(--primary)" }}>{formatScore(selectedNode.blended_score)}</strong>
	                      </div>
	                    ) : null}
	                  </div>
	                  {selectedNode.llm_rationale ? (
	                    <div style={{ border: "1px solid var(--line)", borderRadius: "8px", padding: "12px", background: "#ffffff" }}>
	                      <span style={{ display: "block", color: "var(--muted)", fontSize: "11px", marginBottom: "6px" }}>交付解释</span>
	                      <p style={{ margin: 0, fontSize: "13px", lineHeight: 1.55 }}>{selectedNode.llm_rationale}</p>
	                    </div>
	                  ) : null}
                  
                  {/* Failover simulator interactive block */}
                  <div style={{ border: "1px solid var(--line)", padding: "16px", borderRadius: "8px", background: "rgba(255,255,255,0.02)" }}>
                    <h3 style={{ margin: "0 0 10px", fontSize: "14px", fontWeight: "700" }}>故障风险仿真模拟 (Vulnerability Sim)</h3>
                    {failedNodeId === selectedNode.id ? (
                      <div className="failoverAlert">
                        <div>
                          <h4>已触发故障模拟警告</h4>
                          <p>若【{selectedNode.name}】发生故障断开链路：<br/>将导致 <strong>{impactedNodesCount} 个相关变电站</strong> 及关联电网线路进入红色高风险警报状态，系统通道阻抗与网架连通度下降。</p>
                          <button
                            style={{ marginTop: "12px", border: "1px solid #ef4444", color: "#ef4444", background: "rgba(239, 68, 68, 0.1)", fontSize: "12px", height: "30px" }}
                            onClick={() => setFailedNodeId(null)}
                          >
                            清除故障模拟，恢复链路
                          </button>
                        </div>
                      </div>
                    ) : (
                      <div>
                        <p style={{ margin: "0 0 12px", fontSize: "12px", color: "var(--muted)" }}>通过断开当前节点，模拟变电站故障对周边网架结构及传输路径的受灾影响评估。</p>
                        <button
                          style={{ background: "#dc2626", border: 0, color: "#fff", height: "36px", width: "100%", fontWeight: "600" }}
                          onClick={() => setFailedNodeId(selectedNode.id)}
                        >
                          <Play size={14} /> 启动故障模拟仿真
                        </button>
                      </div>
                    )}
                  </div>
                </>
              ) : (
                <div className="quietBlock">
                  <SlidersHorizontal size={18} />
                  <span>点击右侧列表变电站进行拓扑解析及故障仿真评估</span>
                </div>
              )}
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
  const [dataset, setDataset] = useState<string>("power");

  const overview = useAsync<Overview>(() => getJson("/graph/overview", { dataset }), [dataset]);
  const qa = useAsync<{ items: QaExample[] }>(() => getJson("/qa/examples", { dataset, limit: 120 }), [dataset]);
  const communities = useAsync<Communities>(() => getJson("/communities", { dataset, level: "final", limit: 24 }), [dataset]);

  const nav = [
    { id: "overview" as Page, label: "数据总览", icon: LayoutDashboard },
    { id: "explore" as Page, label: "图谱拓扑", icon: Network },
    { id: "explicit" as Page, label: "关键目标发现", icon: DatabaseZap },
    { id: "powertopology" as Page, label: "电网拓扑", icon: Zap },
    { id: "answers" as Page, label: "智能问答", icon: FileQuestion },
    { id: "history" as Page, label: "历史问题", icon: History },
    { id: "communities" as Page, label: "社团发现", icon: Layers3 }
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
        <header className="globalHeader">
          <div className="sectionTitle">
            <h1>{nav.find((n) => n.id === page)?.label}</h1>
          </div>
          {page !== "powertopology" ? (
            <div className="headerRight">
              <div className="datasetSwitcher">
                {[
                  { id: "power", label: "电力系统" },
                  { id: "hillary", label: "希拉里邮件图谱" },
                  { id: "ep", label: "爱泼斯坦关系图" }
                ].map((ds) => (
                  <button
                    key={ds.id}
                    className={`datasetBtn ${dataset === ds.id ? "active" : ""} ${ds.id}`}
                    onClick={() => {
                      setDataset(ds.id);
                      setExploreEntity(null);
                    }}
                  >
                    {ds.label}
                  </button>
                ))}
              </div>
            </div>
          ) : null}
        </header>

        {page === "overview" ? (
          <OverviewPage
            overview={overview}
            dataset={dataset}
            onOpenExplore={(entityId) => {
              setExploreEntity(entityId);
              setPage("explore");
            }}
          />
        ) : null}
        {page === "explore" ? <ExplorePage initialEntity={exploreEntity} dataset={dataset} /> : null}
        {page === "explicit" ? <ExplicitNodePage dataset={dataset} /> : null}
        {page === "powertopology" ? <PowerTopologyPage /> : null}
        {page === "answers" ? <AnswersPage qa={qa} dataset={dataset} /> : null}
        {page === "history" ? <HistoryPage dataset={dataset} /> : null}
        {page === "communities" ? (
          <CommunitiesPage
            dataset={dataset}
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
