const cities: Record<string, string> = {
  "Ha Noi": "Hà Nội", "Ho Chi Minh": "TP.HCM", "Da Nang": "Đà Nẵng", Remote: "Từ xa",
};
const boards: Record<string, string> = {itviec: "ITviec", topcv: "TopCV", vietnamworks: "VietnamWorks"};

export const cityName = (value: string) => cities[value] ?? value;
export const boardName = (value: string) => boards[value] ?? value;
