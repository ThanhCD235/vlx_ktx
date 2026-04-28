/** @odoo-module **/

import { listView } from "@web/views/list/list_view";
import { ListController } from "@web/views/list/list_controller";
import { FormController } from "@web/views/form/form_controller";
import { registry } from "@web/core/registry";
import { patch } from "@web/core/utils/patch";
import { useService } from "@web/core/utils/hooks";
import { session } from "@web/session";
import * as owl from "@odoo/owl";

// Hàm dùng chung để lọc action menu items
function filterKtxActions(result, props, state) {
    if (result && result.action) {
        result.action = result.action.filter((item) => {
            const itemName = String(item.description || item.name || item.title || "").toLowerCase().trim();
            const isAssignRoom = itemName.includes("x\u1ebfp ph\u00f2ng") || itemName.includes("xếp phòng");
            const isProposeRoom = itemName.includes("\u0111\u1ec1 xu\u1ea5t ktx") || itemName.includes("đề xuất ktx");
            
            // Hide Swap action specifically for vlx_ktx_operation views
            const isSwapRoom = itemName.includes("ho\u00e1n \u0111\u1ed5i ph\u00f2ng ktx") || itemName.includes("swap");
            if (state.isVlxKtxOperationView && isSwapRoom) {
                return false;
            }

            // ===== ẨN ACTIONS THEO MENU - CHO TẤT CẢ USER KỂ CẢ ADMIN =====

            // Menu "Chờ Xếp Phòng": ẩn "Duyệt hàng loạt" và "Từ chối hàng loạt"
            if (props.context && props.context.is_waiting_room_menu) {
                const isMassApprove = itemName.includes("duy\u1ec7t h\u00e0ng lo\u1ea1t") || itemName.includes("duyệt hàng loạt");
                const isMassRefuse = itemName.includes("t\u1eeb ch\u1ed1i h\u00e0ng lo\u1ea1t") || itemName.includes("từ chối hàng loạt");
                if (isMassApprove || isMassRefuse) {
                    return false;
                }
            }

            // Menu "Chờ Duyệt": ẩn "Xếp Phòng" và "Cho Rời Khu"
            if (props.context && props.context.is_waiting_approval_menu) {
                const isHistoryAssignRoom = itemName.includes("x\u1ebfp ph\u00f2ng") || itemName.includes("xếp phòng");
                const isLeaveZone = itemName.includes("cho r\u1eddi khu") || itemName.includes("rời khu");
                if (isHistoryAssignRoom || isLeaveZone) {
                    return false;
                }
            }

            // Nếu là view 'Đã nghỉ việc' (dựa vào context), ẩn cả 2
            if (props.context && (props.context.active_test === false || props.context.search_default_retired)) {
                 if (isAssignRoom || isProposeRoom) return false;
            }

            // Logic phân quyền mới:
            // 1. Quản lý Tổng (Global): Thấy cả Xếp phòng và Đề xuất
            if (state.isGlobalManager) {
                return true;
            }
            
            // 2. Quản lý Khu vực (Area): Chỉ thấy Đề xuất, xóa nút Xếp phòng
            if (state.isAreaManager) {
                if (isAssignRoom) return false;
            }

            // 3. Quản lý KTX (Site): Thấy Xếp phòng (để duyệt), ẩn Đề xuất
            if (state.isSiteManager) {
                if (isProposeRoom) return false;
            }

            return true;
        });
    }
    return result;
}

// Hàm khởi tạo dữ liệu phân quyền dùng chung cho các controller
async function initKtxManagerState(state, orm) {
    if (session.user_id) {
        try {
            const userData = await orm.read("res.users", [session.user_id], ["x_ktx_site_ids", "x_ktx_location_ids"]);
            if (userData && userData[0]) {
                const data = userData[0];
                const hasSites = Array.isArray(data.x_ktx_site_ids) ? data.x_ktx_site_ids.length > 0 : !!data.x_ktx_site_ids;
                const hasLocations = Array.isArray(data.x_ktx_location_ids) ? data.x_ktx_location_ids.length > 0 : !!data.x_ktx_location_ids;
                
                if (hasSites) {
                    state.isSiteManager = true;
                } else if (hasLocations) {
                    state.isAreaManager = true;
                } else {
                    state.isGlobalManager = true;
                }
            }
        } catch (e) {
            console.error("Ktx Manager logic failed to load user data", e);
            state.isGlobalManager = true; 
        }
    }
}

// Patch ListController TOÀN CỤC cho các tính năng vận hành KTX
patch(ListController.prototype, {
    setup() {
        super.setup();
        this.actionService = useService("action");
        this.orm = useService("orm");
        this.isSiteManager = false;
        this.isAreaManager = false;
        this.isGlobalManager = false;
        this.isAccountant = false;
        this.isErpManager = false;

        owl.onWillStart(async () => {
            if (['hr.applicant', 'ktx.history', 'ktx.utility.reading.room'].includes(this.props.resModel)) {
                await initKtxManagerState(this, this.orm);
                
                if (this.props.resModel === 'ktx.utility.reading.room') {
                    const [accGroup, erpGroup] = await Promise.all([
                        this.orm.call("ir.model.data", "check_object_reference", ["vlx_ktx", "group_vlx_accounting"]),
                        this.orm.call("ir.model.data", "check_object_reference", ["base", "group_erp_manager"])
                    ]);
                    
                    const checks = await Promise.all([
                        accGroup ? this.orm.searchCount("res.groups", [["id", "=", accGroup[1]], ["users", "in", [session.user_id]]]) : Promise.resolve(0),
                        erpGroup ? this.orm.searchCount("res.groups", [["id", "=", erpGroup[1]], ["users", "in", [session.user_id]]]) : Promise.resolve(0)
                    ]);
                    
                    this.isAccountant = checks[0] > 0;
                    this.isErpManager = checks[1] > 0;
                    
                    if (!session.is_admin && !this.isErpManager && !this.isAccountant) {
                        this.activeActions.export = false;
                        document.body.classList.add('vlx_hide_utility_export');
                    } else {
                        document.body.classList.remove('vlx_hide_utility_export');
                    }
                } else {
                    document.body.classList.remove('vlx_hide_utility_export');
                }
            }
        });

        owl.onWillUnmount(() => {
            document.body.classList.remove('vlx_hide_utility_export');
        });
    },

    onChoNghiLam() {
        if (confirm("Bạn có chắc chắn muốn cho những ứng viên này nghỉ làm không?")) {
            this.actionService.doAction("vlx_ktx_operation.action_quit_job_operation", {
                additionalContext: this.props.context,
                onClose: () => this.model.load(),
            });
        }
    },

    get actionMenuItems() {
        const result = super.actionMenuItems;
        if (['hr.applicant', 'ktx.history'].includes(this.props.resModel) && result) {
            const newResult = Object.assign({}, result);
            if (newResult.action) {
                newResult.action = [...newResult.action];
            }
            return filterKtxActions(newResult, this.props, this);
        }
        return result;
    }
});

// Patch FormController TOÀN CỤC để đồng bộ hành động trong Form view
patch(FormController.prototype, {
    setup() {
        super.setup();
        this.orm = useService("orm");
        this.isSiteManager = false;
        this.isAreaManager = false;
        this.isGlobalManager = false;
        
        owl.onWillStart(async () => {
            if (['hr.applicant', 'ktx.history'].includes(this.props.resModel)) {
                await initKtxManagerState(this, this.orm);
            }
        });
    },

    get actionMenuItems() {
        const result = super.actionMenuItems;
        if (['hr.applicant', 'ktx.history'].includes(this.props.resModel) && result) {
            const newResult = Object.assign({}, result);
            if (newResult.action) {
                newResult.action = [...newResult.action];
            }
            return filterKtxActions(newResult, this.props, this);
        }
        return result;
    }
});

export class VlxApplicantListController extends ListController {
    setup() {
        super.setup();
        this.isVlxKtxOperationView = true;
    }
}

export const vlxApplicantListView = {
    ...listView,
    Controller: VlxApplicantListController,
};

registry.category("views").add("vlx_applicant_list_custom", vlxApplicantListView);
registry.category("views").add("vlx_retired_list", vlxApplicantListView);
