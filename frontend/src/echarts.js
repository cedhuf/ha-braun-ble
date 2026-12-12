// Only what the charts use, loaded on the first person page.
import * as echarts from "echarts/core";
import { BarChart, LineChart } from "echarts/charts";
import { GridComponent, TooltipComponent } from "echarts/components";
import { SVGRenderer } from "echarts/renderers";
import langFR from "echarts/i18n/langFR-obj.js";

echarts.use([BarChart, LineChart, GridComponent, TooltipComponent, SVGRenderer]);
echarts.registerLocale("FR", langFR);

export default echarts;
